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
