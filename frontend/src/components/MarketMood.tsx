import { useEffect, useState } from "react";
import { api, type MarketMood as Data } from "../api";
import { day } from "../format";

/** News tone, fear, policy uncertainty and war risk against their last three years. Background, never a signal. */
export default function MarketMood({ refreshKey }: { refreshKey: number }) {
  const [data, setData] = useState<Data | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;
    api
      .mood()
      .then((d) => !cancelled && (setData(d), setError(null)))
      .catch((e: Error) => !cancelled && setError(e.message));
    return () => {
      cancelled = true;
    };
  }, [refreshKey]);

  return (
    <section className="card wide-card" aria-label="Market mood">
      <div className="card-title">
        <h2>Market mood</h2>
        <span className="chip">Background, not a signal</span>
      </div>
      {error && <p className="error">{error}</p>}
      {!data && !error && <p className="muted">Loading the market mood…</p>}
      {data && (
        <>
          <div className="regime-stats mood">
            {data.parts.map((p) => (
              <div key={p.key} data-testid={`mood-${p.key}`}>
                <span className="muted small">{p.name}</span>
                <b>{p.level ? p.level[0].toUpperCase() + p.level.slice(1) : "–"}</b>
                <span className="small">{p.text}</span>
                {p.date && <span className="muted small">{day(p.date)}</span>}
              </div>
            ))}
          </div>
          <p className="muted small">
            Low and high compare with the last three years. In tests since 2000 the news, policy and war levels did not
            help to time buys or sells.
          </p>
          <p className="muted small" data-testid="mood-trials">
            On trial, not advice.{" "}
            {data.extreme_fear &&
              `Extreme fear: ${data.extreme_fear.in_position ? "holding until the VIX closes below 25" : "waiting for a VIX close above 40"} (now ${data.extreme_fear.vix}). `}
            News score:{" "}
            {data.news_score.since
              ? `${data.news_score.days} ${data.news_score.days === 1 ? "day" : "days"} saved since ${day(data.news_score.since)}, to be judged after at least six months.`
              : "starts with the next scan."}
          </p>
          <p className="muted small">
            Sources: San Francisco Fed (Daily News Sentiment Index), policyuncertainty.com (Baker, Bloom and Davis),
            Caldara and Iacoviello (Geopolitical Risk Index).
          </p>
        </>
      )}
    </section>
  );
}
