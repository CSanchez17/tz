import { useEffect, useRef, useState } from "react";
import { api, type AssetBackground, type NewsItem, type NewsTone } from "../api";
import { day, time } from "../format";
import { Headline, MarkButtons, ToneBadge } from "./NewsMark";
import Thumb from "./Thumb";

interface Props {
  symbol: string;
  onMarked: () => void;
}

export default function NewsCard({ symbol, onMarked }: Props) {
  const [error, setError] = useState<string | null>(null);
  const [items, setItems] = useState<NewsItem[] | null>(null);
  const [background, setBackground] = useState<AssetBackground | null>(null);
  useEffect(() => {
    let cancelled = false;
    setItems(null);
    setBackground(null);
    setError(null);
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
  const current = useRef(symbol);
  current.current = symbol;
  const mark = async (headline: string, value: NewsTone["mark"] | null) => {
    try {
      await api.setNewsMark(symbol, headline, value);
      onMarked();
      const fresh = await api.news(symbol);
      if (current.current !== symbol) return; // another symbol was opened meanwhile
      setItems(fresh);
      setError(null);
    } catch (e) {
      if (current.current === symbol) setError(`Your mark was not saved: ${(e as Error).message}`);
    }
  };
  const count = (mark: string) => items?.filter((n) => n.tone.mark === mark).length ?? 0;
  return (
    <section className="card news-card" aria-label="News">
      <div className="card-title">
        <h2>News · {symbol}</h2>
        {items && items.length > 0 && (
          <span className="news-count" data-testid="news-count">
            <span className="up"><Thumb up /> {count("good")} good</span> <span className="down"><Thumb up={false} /> {count("bad")} bad</span>
          </span>
        )}
      </div>
      {background?.results && (
        <p className="news-note" data-testid="results-warning">
          <b>Company results on {day(background.results.date)}.</b> {background.results.text}
          {background.results.size && ` ${background.results.size}`}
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
      {error && <p className="error">{error}</p>}
      {items === null && <p className="muted">Loading…</p>}
      {items?.length === 0 && <p className="empty">No recent headlines.</p>}
      {items && items.length > 0 && (
        <ul className="news">
          {items.map((n, i) => (
            <li key={i}>
              <Headline item={n} />{" "}
              <ToneBadge tone={n.tone} />
              <MarkButtons tone={n.tone} onMark={(m) => mark(n.headline, m)} />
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
          neutral. Read the article before acting on a mark. If you disagree, set your own with <Thumb up /> <Thumb up={false} /> ●: the news signal then uses yours.
        </p>
      )}
    </section>
  );
}
