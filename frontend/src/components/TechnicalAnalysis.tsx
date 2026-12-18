import { useEffect, useState } from "react";
import { api, type Strategies } from "../api";
import { day } from "../format";
import VerdictBox from "./VerdictBox";

interface Props {
  symbol: string;
  refreshKey: number | undefined;
  currency?: string;
}

export default function TechnicalAnalysis({ symbol, refreshKey, currency }: Props) {
  const [data, setData] = useState<Strategies | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;
    setData(null);
    api
      .strategies(symbol)
      .then((res) => {
        if (cancelled) return;
        setData(res);
        setError(null);
      })
      .catch((e: Error) => !cancelled && setError(e.message));
    return () => {
      cancelled = true;
    };
  }, [symbol, refreshKey]);

  return (
    <section className="card ta-card" aria-label="Technical analysis" data-tour="ta">
      <div className="card-title">
        <h2>
          Technical analysis · {symbol}{" "}
          {data && data.ready_count > 0 && (
            <span className="num muted">
              · {data.long_count}/{data.ready_count} long
            </span>
          )}
        </h2>
        <span className="muted small">daily, last close</span>
      </div>
      {error && <p className="error">{error}</p>}
      {!data && !error && <p className="muted">Loading…</p>}
      {data && <VerdictBox verdict={data.verdict} currency={currency} asOf={`${day(data.bar_ts)} close`} />}
      {data && (
        <ul className="strategies ta-grid">
          {data.strategies.map((s) => (
            <li key={s.id} data-testid={`strategy-${s.id}`}>
              <div className="strategy-head">
                <strong>{s.name}</strong>
                <span className={`badge action-${s.action.toLowerCase()}`}>{s.action}</span>
              </div>
              <p className="num clamp" title={s.guidance}>
                {s.guidance}
              </p>
              <details>
                <summary>Rules and evidence</summary>
                <p>
                  <b>{s.kind}.</b> {s.rules}
                </p>
                <p className="muted">{s.evidence}</p>
                <a href={s.source} target="_blank" rel="noreferrer">
                  Source
                </a>
              </details>
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}
