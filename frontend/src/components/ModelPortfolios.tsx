import { useEffect, useState } from "react";
import { api, type ModelPortfolios as Data } from "../api";
import { day, price } from "../format";

const pct = (x: number, digits: number) => `${x > 0 ? "+" : ""}${x.toFixed(digits)}%`;

/** Well-known fund portfolios with pretend money, next to the S&P 500. On trial, not part of the advice. */
export default function ModelPortfolios() {
  const [data, setData] = useState<Data | null>(null);
  useEffect(() => {
    api.modelPortfolios().then(setData).catch(() => undefined); // off in the multi-user edition
  }, []);
  if (!data) return null;
  return (
    <section className="card paper-card" aria-label="Model portfolios">
      <div className="card-title">
        <h2>Model portfolios (test)</h2>
      </div>
      <p className="muted small">
        Four portfolios of well-known investors with {price(data.start_value)} USD of pretend money each, next to the S&amp;P
        500. This is not advice and changes nothing in it. The two portfolios with monthly choices are checked on the first
        trading day of each month. Dividends and trading costs are included. The funds are listed in the US, and brokers in
        the EU usually don't sell them to private customers.
      </p>
      {data.portfolios.length === 0 ? (
        <p className="empty">The record starts a few minutes after the app, with the last US close.</p>
      ) : (
        <>
          <div className="table-wrap">
            <table className="table models-table" aria-label="Model portfolios">
              <thead>
                <tr>
                  <th>Portfolio</th>
                  <th>Owns now</th>
                  <th>Worth now</th>
                  <th>Worst fall</th>
                  <th>Tested since 2000</th>
                </tr>
              </thead>
              <tbody className="num">
                {data.portfolios.map((p) => (
                  <tr key={p.id} data-testid={`model-${p.id}`}>
                    <td>
                      <strong>{p.name}</strong>
                      <div className="muted small">{p.rule}</div>
                    </td>
                    <td>
                      {p.owns.map((o) => (
                        <div key={o.symbol}>
                          {o.weight_pct}% {o.name} <span className="muted">({o.symbol})</span>
                        </div>
                      ))}
                    </td>
                    <td>
                      {price(p.value)}
                      <div className={`small ${p.return_pct >= 0 ? "up" : "down"}`}>{pct(p.return_pct, 2)}</div>
                    </td>
                    <td>{pct(p.worst_pct, 1)}</td>
                    <td>
                      {pct(p.tested.per_year_pct, 1)} a year
                      <div className="muted small">worst fall {p.tested.worst_pct}%</div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <p className="muted small">
            Bought on {day(data.start!)}, prices of {day(data.day!)}. The test runs from September 2000 to December 2026. Both
            monthly rules were published late in that period, so expect less from them. Since 2013 the S&amp;P 500 did better
            than all four.
          </p>
        </>
      )}
    </section>
  );
}
