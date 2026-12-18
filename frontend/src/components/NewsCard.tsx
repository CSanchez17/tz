import { useEffect, useState } from "react";
import { api, type NewsItem } from "../api";
import { time } from "../format";

export default function NewsCard({ symbol }: { symbol: string }) {
  const [items, setItems] = useState<NewsItem[] | null>(null);
  useEffect(() => {
    let cancelled = false;
    setItems(null);
    api
      .news(symbol)
      .then((n) => !cancelled && setItems(n))
      .catch(() => !cancelled && setItems([]));
    return () => {
      cancelled = true;
    };
  }, [symbol]);
  return (
    <section className="card news-card" aria-label="News">
      <div className="card-title">
        <h2>News · {symbol}</h2>
      </div>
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
              <small className="muted">
                {[n.source, n.datetime && time(n.datetime)].filter(Boolean).join(" · ")}
              </small>
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}
