import { useEffect, useState } from "react";
import { api, type AssetBackground, type NewsItem } from "../api";
import { day, time } from "../format";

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
  const count = (kind: string) => items?.filter((n) => n.check?.kind === kind).length ?? 0;
  const warnings = count("warning");
  return (
    <section className="card news-card" aria-label="News">
      <div className="card-title">
        <h2>News · {symbol}</h2>
        {items && items.length > 0 && (
          <span className={`badge ${warnings ? "news-warning" : "news-ok"}`} data-testid="news-check">
            {warnings ? `${warnings} warning${warnings > 1 ? "s" : ""}` : "No warnings"}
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
              {n.url ? (
                <a href={n.url} target="_blank" rel="noreferrer">
                  {n.headline}
                </a>
              ) : (
                <span>{n.headline}</span>
              )}
              {n.check && <span className={`badge news-${n.check.kind}`}>{n.check.tag}</span>}
              <small className="muted">
                {[n.source, n.datetime && time(n.datetime)].filter(Boolean).join(" · ")}
              </small>
            </li>
          ))}
        </ul>
      )}
      {items && items.length > 0 && (
        <p className="muted small">
          News check: headlines are scanned for warning signs (share offerings, lawsuits, probes, short-seller reports),
          good news and hype, using word lists, not AI. {count("good")} good, {count("hype")} hype. Read the article
          before acting on a tag.
        </p>
      )}
    </section>
  );
}
