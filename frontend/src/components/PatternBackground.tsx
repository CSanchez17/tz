import { useEffect, useState } from "react";
import { api, type PatternBackground as Data } from "../api";

const NOTE = "Background, not a signal";

function useBackground() {
  const [data, setData] = useState<Data | null>(null);
  const [error, setError] = useState<string | null>(null);
  useEffect(() => {
    let cancelled = false;
    api
      .patternBackground()
      .then((d) => !cancelled && setData(d))
      .catch((e: Error) => !cancelled && setError(e.message));
    return () => {
      cancelled = true;
    };
  }, []);
  return { data, error };
}

/** One line under the patterns of a symbol. */
export function PatternBackgroundLine() {
  const { data } = useBackground();
  if (!data) return null;
  return (
    <p data-testid="pattern-background-line">
      <b>US economy.</b> {data.summary} <span className="muted small">{NOTE}. Details are in the Patterns tab.</span>
    </p>
  );
}

/** US recession, early warning and Fed direction, each with how earlier Ws of the S&P 500 ended in that situation. */
export default function PatternBackground() {
  const { data, error } = useBackground();
  return (
    <section className="card wide-card" aria-label="Recession and Fed">
      <div className="card-title">
        <h2>Recession and Fed</h2>
        <span className="chip">{NOTE}</span>
      </div>
      {error && <p className="error">{error}</p>}
      {!data && !error && <p className="muted">Loading…</p>}
      {data && (
        <>
          <div className="regime-stats mood">
            {data.parts.map((p) => (
              <div key={p.key} data-testid={`economy-${p.key}`}>
                <span className="muted small">{p.name}</span>
                <b>{p.label}</b>
                <span className="small">{p.text}</span>
                {p.past && <span className="muted small">{p.past}</span>}
              </div>
            ))}
          </div>
          <p className="muted small">
            Counted on the 26 Ws of the S&P 500 since 1962 that closed above their middle peak, with only what was known on that day:
            too few for a rule. Not checked for crypto. Sources: US Bureau of Labor Statistics, New York Fed, Yahoo Finance.
          </p>
        </>
      )}
    </section>
  );
}
