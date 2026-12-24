import { useEffect, useState } from "react";
import { api, type PaperRecord as Record } from "../api";
import { day, price } from "../format";

const pct = (x: number | null) => (x === null ? "–" : `${x > 0 ? "+" : ""}${x.toFixed(2)}%`);
const tone = (x: number | null) => (x === null ? "" : x > 0 ? "up" : "down");

/** Every live BUY/SELL alert replayed as a pretend trade: does following the alerts make money? */
export default function PaperRecord() {
  const [r, setR] = useState<Record | null>(null);
  const [error, setError] = useState<string | null>(null);
  useEffect(() => {
    api.paper().then(setR).catch((e: Error) => setError(e.message));
  }, []);

  return (
    <section className="card paper-card" aria-label="Paper record">
      <div className="card-title">
        <h2>Paper record</h2>
        {r && <span className="chip">{r.trades.length} pretend trades</span>}
        <a className="link" href="/track-record" target="_blank" rel="noreferrer">
          Public page ↗
        </a>
      </div>
      <p className="muted small">
        Every BUY and SELL alert the app gives is recorded here as a pretend trade at that day's close, with costs. No
        money is used. After a few months this shows whether following the alerts would really have made money. Aim for
        at least 200 closed trades or 3 months before trusting it with real money. Six signals
        are on trial, only recorded here, and do not change the daily advice: "Deep fall (test)" for stocks and ETFs, "Combined
        signal (test)" for broad index funds, which often buys only part of the planned amount, and "Extreme fear (test)"
        for stocks, ETFs and indices, which buys when the VIX closes above 40 and sells when it closes below 25. "Dip trade (test)" buys
        a short drop in Apple, Microsoft, Nvidia, SPY and QQQ with a limit order, at two depths. "Monthly round (test)" and "Long-term round (test)" are the rules behind the
        rounds for assets held for months or years.
      </p>
      {error && <p className="error">{error}</p>}
      {!r && !error && <p className="muted">Loading…</p>}
      {r && r.trades.length === 0 && <p className="empty">No alerts yet. The first BUY alert starts the record.</p>}
      {r && r.trades.length > 0 && (
        <>
          <div className="table-wrap">
            <table className="table" aria-label="Paper record by strategy">
              <thead>
                <tr>
                  <th>Strategy</th>
                  <th>Closed</th>
                  <th>Still open</th>
                  <th>Won</th>
                  <th>Average</th>
                  <th>Total</th>
                </tr>
              </thead>
              <tbody className="num">
                {r.summary.map((s) => (
                  <tr key={s.strategy}>
                    <td>{s.strategy_name}</td>
                    <td>{s.closed}</td>
                    <td>{s.open}</td>
                    <td>{s.win_rate === null ? "–" : `${Math.round(s.win_rate * 100)}%`}</td>
                    <td className={tone(s.avg_return_pct)}>{pct(s.avg_return_pct)}</td>
                    <td className={tone(s.closed ? s.total_return_pct : null)}>{s.closed ? pct(s.total_return_pct) : "–"}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <div className="table-wrap">
            <table className="table" aria-label="Pretend trades">
              <thead>
                <tr>
                  <th>Symbol</th>
                  <th>Strategy</th>
                  <th>Bought</th>
                  <th>Sold</th>
                  <th>Result</th>
                </tr>
              </thead>
              <tbody className="num">
                {r.trades.map((t) => (
                  <tr key={`${t.strategy}:${t.symbol}:${t.entry_date}`}>
                    <td>{t.symbol}</td>
                    <td>{t.strategy_name}</td>
                    <td>
                      {day(t.entry_date)} at {price(t.entry_price)}
                    </td>
                    <td>{t.open ? "still holding" : `${day(t.exit_date!)} at ${price(t.exit_price!)}`}</td>
                    <td className={tone(t.return_pct)}>
                      {pct(t.return_pct)}
                      {t.open && t.return_pct !== null && " so far"}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </>
      )}
    </section>
  );
}
