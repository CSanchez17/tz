import { useEffect, useState } from "react";
import { api, type AssetBackground, type NewsItem } from "../api";
import { day, time } from "../format";
import { Headline, ToneBadge } from "./NewsMark";

export default function NewsCard({ symbol }: { symbol: string }) {
  const [items, setItems] = useState<NewsItem[] | null>(null);
  const [background, setBackground] = useState<AssetBackground | null>(null);
  useEffect(() => {
    let cancelled = false;
    setItems(null);
    setBackground(null);
    api
      .news(symbol)
      .then((n) => !cancelled && setItems(n))
      .catch(() => !cancelled && setItems([]));
    api
      .background(symbol)
      .then((b) => !cancelled && setBackground(b))
      .catch(() => {}); // extra information only
    return () => {
      cancelled = true;
    };
  }, [symbol]);
  const count = (mark: string) => items?.filter((n) => n.tone.mark === mark).length ?? 0;
  return (
    <section className="card news-card" aria-label="News">
      <div className="card-title">
        <h2>News · {symbol}</h2>
        {items && items.length > 0 && (
          <span className="news-count" data-testid="news-count">
            <span className="up">▲ {count("good")} good</span> <span className="down">▼ {count("bad")} bad</span>
          </span>
        )}
      </div>
      {background?.results && (
        <p className="news-note" data-testid="results-warning">
          <b>Company results on {day(background.results.date)}.</b> {background.results.text}
        </p>
      )}
      {background?.move && (
        <div className="news-note" data-testid="why-moved">
          <b>
            Why did it move? {background.move.move_pct > 0 ? "+" : ""}
            {background.move.move_pct.toFixed(1)}% on {day(background.move.date)}, {background.move.times_normal} times its
            normal day.
          </b>{" "}
          {background.move.text}
          {background.move.headlines.length > 0 && (
            <ul>
              {background.move.headlines.map((h, i) => (
                <li key={i}>{h.headline}</li>
              ))}
            </ul>
          )}
        </div>
      )}
      {items === null && <p className="muted">Loading…</p>}
      {items?.length === 0 && <p className="empty">No recent headlines.</p>}
      {items && items.length > 0 && (
        <ul className="news">
          {items.map((n, i) => (
            <li key={i}>
              <Headline item={n} />{" "}
              <ToneBadge tone={n.tone} />
              <small className="muted">
                {[n.source, n.datetime && time(n.datetime)].filter(Boolean).join(" · ")}
              </small>
            </li>
          ))}
        </ul>
      )}
      {items && items.length > 0 && (
        <p className="muted small">
          Good or bad for {symbol}, by word rules on the headline, not AI. Questions, opinions and unclear headlines stay
          neutral. Read the article before acting on a mark.
        </p>
      )}
    </section>
  );
}
