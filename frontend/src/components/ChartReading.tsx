import { useEffect, useState } from "react";
import { api, type ChartRead, type PatternPeriod } from "../api";
import { lean, patternText, savedNote } from "../chart/patterns";
import { usePatterns } from "../chart/usePatterns";
import { price } from "../format";
import { PatternBackgroundLine } from "./PatternBackground";

interface Props {
  symbol: string;
  crypto?: boolean;
  refreshKey?: number;
}

const STRUCTURE: Record<string, string> = {
  uptrend: "Uptrend",
  downtrend: "Downtrend",
  range: "Sideways",
  unclear: "Unclear",
};

const PERIODS: [PatternPeriod, string][] = [
  ["1h", "Hour"],
  ["1d", "Day"],
  ["1M", "Month"],
  ["1Y", "Year"],
];

/** What an analyst would say looking at the daily chart, computed from the prices (no picture involved). */
export default function ChartReading({ symbol, crypto = false, refreshKey }: Props) {
  const [data, setData] = useState<ChartRead | null>(null);
  const named = usePatterns(symbol, { reload: refreshKey });
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;
    setData(null);
    api
      .chartRead(symbol)
      .then((d) => !cancelled && (setData(d), setError(null)))
      .catch((e: Error) => !cancelled && setError(e.message));
    return () => {
      cancelled = true;
    };
  }, [symbol, refreshKey]);

  const r = data?.reading;
  return (
    <section className="card" aria-label="Chart reading">
      <div className="card-title">
        <h2>Chart reading · {symbol}</h2>
        {r && <span className={`badge structure-${r.structure}`}>{STRUCTURE[r.structure]}</span>}
      </div>
      {error && <p className="error">{error}</p>}
      {!data && !error && <p className="muted">Reading the chart…</p>}
      {data && !r && <p className="muted">Needs at least 80 daily bars.</p>}
      {r && (
        <>
          <div className="read-levels num">
            <div data-testid="read-resistances">
              <b className="down">Resistance</b>{" "}
              {r.resistances.length ? r.resistances.map((l) => price(l.price)).join(" · ") : "none (at highs)"}
            </div>
            <div data-testid="read-supports">
              <b className="up">Support</b> {r.supports.length ? r.supports.map((l) => price(l.price)).join(" · ") : "none (at lows)"}
            </div>
          </div>
          <div lang={data.lang} className="commentary" data-testid="read-commentary">
            {data.commentary.map((line, i) => (
              <p key={i}>{line}</p>
            ))}
          </div>
          {named && (
            <div className="read-patterns" data-testid="read-patterns">
              <h3>Patterns</h3>
              {PERIODS.map(([id, label]) => (
                <div key={id} className="read-period">
                  <b className="muted">{label}</b>
                  <div>
                    {named.saved_until[id] && <p className="saved">{savedNote(named.saved_until[id], id === "1h")}</p>}
                    {named.patterns[id]?.map((p) => (
                      <p key={p.id + p.start}>
                        <b className={lean(p) > 0 ? "up" : lean(p) < 0 ? "down" : ""}>{p.name}.</b> {patternText(p, id === "1h")}
                      </p>
                    ))}
                    {!named.patterns[id]?.length && <p className="muted">No named pattern</p>}
                  </div>
                </div>
              ))}
              {!crypto && <PatternBackgroundLine />}
              <p className="muted small">
                Examples of every pattern are in the Patterns tab. In our test they were no better than random days, so they are not
                part of the advice.
              </p>
            </div>
          )}
          <p className="muted small">
            Computed from daily prices: turning points, how often each level was touched, closes beyond them and RSI.
            Open "Rule details" under the chart and pick "Chart reading" to see the levels and marks. Sweeps and false breakouts are a
            trader-community idea without academic validation: treat them as a hypothesis. Information, not personal
            advice.
          </p>
        </>
      )}
    </section>
  );
}
