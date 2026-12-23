import { useEffect, useState } from "react";
import { api, type BuyPlan as Data } from "../api";
import { price } from "../format";

interface Props {
  symbol: string;
  refreshKey?: number;
}

const STATUS: Record<string, string> = { buy: "Buy now", wait: "Wait", limit: "Limit order" };

/** Staged entry for the selected symbol: three thirds, when to add on strength, when the idea is wrong, how much. */
export default function BuyPlan({ symbol, refreshKey }: Props) {
  const [data, setData] = useState<Data | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;
    setData(null);
    api
      .buyPlan(symbol)
      .then((d) => !cancelled && (setData(d), setError(null)))
      .catch((e: Error) => !cancelled && setError(e.message));
    return () => {
      cancelled = true;
    };
  }, [symbol, refreshKey]);

  const p = data?.plan;
  const cur = data && data.currency !== "USD" ? ` ${data.currency}` : "";
  return (
    <section className="card" aria-label="Buy plan">
      <div className="card-title">
        <h2>Buy plan · {symbol}</h2>
        {p && (
          <span className={`badge ${p.structure_broken ? "plan-sell" : "plan-hold"}`}>
            {p.structure_broken ? "Structure broken" : `Volatility ${p.volatility}`}
          </span>
        )}
      </div>
      {error && <p className="error">{error}</p>}
      {!data && !error && <p className="muted">Loading the buy plan…</p>}
      {data && !p && <p className="muted">Needs at least 20 daily prices (a month of trading).</p>}
      {data?.index_only && p && (
        <p className="muted small">An index can't be bought directly: use a fund that tracks it (e.g. SPY or SXR8.DE).</p>
      )}
      {p && (
        <>
          <p data-testid="buy-plan-summary">
            <b>{p.summary}</b>
          </p>
          <table className="table tranche-table" aria-label="Tranches">
            <thead>
              <tr>
                <th>Tranche</th>
                <th>Zone</th>
                <th>Why there</th>
                <th>Order</th>
              </tr>
            </thead>
            <tbody>
              {p.tranches.map((t) => (
                <tr key={t.n} data-testid={`tranche-${t.n}`}>
                  <td>
                    {t.n}. {t.label} <span className="muted small">({p.young ? "1/2" : "1/3"})</span>
                  </td>
                  <td className="num">
                    {price(t.low)} – {price(t.high)}
                    {cur}
                  </td>
                  <td className="muted small">{t.basis}</td>
                  <td>
                    <span className={`badge tranche-${t.status}`}>{STATUS[t.status]}</span>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
          <ul className="plan-rules">
            <li>
              <b>Add on strength:</b> a daily close above <b>{price(p.breakout)}</b>
              {cur} (the 55-day high) confirms a breakout.
            </li>
            <li data-testid="structural-stop">
              <b>Idea wrong:</b> a weekly close below <b>{price(p.structural_stop)}</b>
              {cur} (52-week low − 2 ATR). Last weekly close {price(p.weekly_close)}.
            </li>
            <li data-testid="position-size">
              <b>Size:</b>{" "}
              {p.max_position_pct !== null ? (
                <>
                  risking {p.risk_pct}% of your capital, at most <b>{p.max_position_pct}%</b> of it in this position (the
                  stop is {p.stop_distance_pct}% below the average entry).
                </>
              ) : (
                "no new position while the structure is broken."
              )}{" "}
              Daily range (ATR) {p.atr_pct}% of the price.
            </li>
            {data.results?.size && (
              <li data-testid="results-size">
                <b>Results on {new Date(`${data.results.date}T12:00:00Z`).toLocaleDateString("en-US", { month: "short", day: "numeric" })}:</b>{" "}
                {data.results.size} The smaller of the two limits counts.
              </li>
            )}
            {data.currency_risk && (
              <li data-testid="currency-risk">
                <b>Currency:</b> {data.currency_risk.text}
              </li>
            )}
          </ul>
          <p className="muted small">
            Levels are recalculated every day from prices. Rules-based information, not investment advice.
          </p>
        </>
      )}
    </section>
  );
}
