import { useEffect, useState } from "react";
import { api, type Strategies } from "../api";

interface Props {
  symbol: string;
  refreshKey: number | undefined;
}

export default function TechnicalAnalysis({ symbol, refreshKey }: Props) {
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
    <section className="section" aria-label="Technical analysis" data-tour="ta">
      <h3>
        Technical analysis (daily){" "}
        {data && (
          <span className="num">
            · {data.long_count}/{data.strategies.length} long
          </span>
        )}
      </h3>
      {error && <p className="error">{error}</p>}
      {!data && !error && <p className="muted">Loading…</p>}
      {data && (
        <ul className="strategies">
          {data.strategies.map((s) => (
            <li key={s.id} data-testid={`strategy-${s.id}`}>
              <div className="strategy-head">
                <strong>{s.name}</strong>
                <span className={`badge action-${s.action.toLowerCase()}`}>{s.action}</span>
              </div>
              <p className="num">{s.guidance}</p>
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
      <p className="muted small">
        Evaluated on closed daily bars, long or flat. BUY/SELL = the state changed on the last bar (an alert is stored);
        HOLD = stay in; WAIT = stay out. Check the backtest per symbol under Performance.
      </p>
    </section>
  );
}
