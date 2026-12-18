import { useEffect, useState } from "react";
import { api, type ChartRead } from "../api";
import { price } from "../format";

interface Props {
  symbol: string;
  refreshKey?: number;
}

const STRUCTURE: Record<string, string> = {
  uptrend: "Uptrend",
  downtrend: "Downtrend",
  range: "Sideways",
  unclear: "Unclear",
};

/** What an analyst would say looking at the daily chart, computed from the prices (no picture involved). */
export default function ChartReading({ symbol, refreshKey }: Props) {
  const [data, setData] = useState<ChartRead | null>(null);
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
          <p className="muted small">
            Computed from daily prices: turning points, how often each level was touched, closes beyond them and RSI.
            Pick "Chart reading" under the chart to see the levels and marks. Sweeps and false breakouts are a
            trader-community idea without academic validation: treat them as a hypothesis. Information, not personal
            advice.
          </p>
        </>
      )}
    </section>
  );
}
