import { useEffect, useState } from "react";
import { api, type TrackRecord as Record } from "../api";
import { day, price, time } from "../format";
import { ExperimentalBadge } from "./StatusBadge";

const pct = (x: number | null) => (x === null ? "–" : `${x > 0 ? "+" : ""}${x.toFixed(2)}%`);
const tone = (x: number | null) => (x === null ? "" : x > 0 ? "up" : "down");
const OUTCOME: { [k: string]: string } = {
  OPEN: "Running",
  NOT_FILLED: "Not filled",
  SL: "Stopped out",
  TP1: "Half at target 1, rest at entry",
  TP2: "Both targets",
};

/** Public, read-only track record: every alert with the time it was given and its result, losses included. */
export default function TrackRecord() {
  const [r, setR] = useState<Record | null>(null);
  const [error, setError] = useState<string | null>(null);
  useEffect(() => {
    document.title = "Traderz · Track record";
    api.trackRecord().then(setR).catch((e: Error) => setError(e.message));
  }, []);

  return (
    <div className="app track-record">
      <header>
        <div className="brand">
          Trader<span>z</span>
        </div>
        <strong>Track record</strong>
      </header>
      <main className="track" aria-label="Track record">
        <section className="card">
          <p>
            Every alert Traderz gives is stored with the time it was given, before the price moves, and graded
            automatically. Nothing is removed: losses stay in the record. Results are pretend trades at the day's close
            with fees and slippage; taxes are not included.
            {r?.since && <> Record started {day(r.since)}.</>}
          </p>
          <p className="muted small">
            Research software, not investment advice. Past results do not predict future results. The same alerts go to
            every user; nothing here is tailored to anyone's situation.
          </p>
        </section>
        {error && <p className="error">{error}</p>}
        {!r && !error && <p className="muted">Loading…</p>}
        {r && (
          <>
            <section className="card" aria-label="Results by strategy">
              <div className="card-title">
                <h2>Results by strategy</h2>
                <span className="chip">{r.trades.length} trades</span>
              </div>
              {r.strategies.length === 0 ? (
                <p className="empty">No alerts yet.</p>
              ) : (
                <div className="table-wrap">
                  <table className="table">
                    <thead>
                      <tr>
                        <th>Strategy</th>
                        <th>Closed</th>
                        <th>Open</th>
                        <th>Won</th>
                        <th>Average</th>
                        <th>Total</th>
                      </tr>
                    </thead>
                    <tbody className="num">
                      {r.strategies.map((s) => (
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
              )}
            </section>
            {r.trades.length > 0 && (
              <section className="card" aria-label="Every alert">
                <div className="card-title">
                  <h2>Every alert</h2>
                </div>
                <div className="table-wrap">
                  <table className="table">
                    <thead>
                      <tr>
                        <th>Symbol</th>
                        <th>Strategy</th>
                        <th>Buy alert given</th>
                        <th>Sell alert given</th>
                        <th>Result</th>
                      </tr>
                    </thead>
                    <tbody className="num">
                      {r.trades.map((t) => (
                        <tr key={`${t.strategy}:${t.symbol}:${t.entry_date}`}>
                          <td>{t.symbol}</td>
                          <td>{t.strategy_name}</td>
                          <td>
                            {t.entry_given_at ? time(t.entry_given_at) : day(t.entry_date)} · {price(t.entry_price)}
                          </td>
                          <td>
                            {t.open
                              ? "still open"
                              : `${t.exit_given_at ? time(t.exit_given_at) : day(t.exit_date!)} · ${price(t.exit_price!)}`}
                          </td>
                          <td className={tone(t.return_pct)}>
                            {pct(t.return_pct)}
                            {t.open && t.return_pct !== null && " so far"}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </section>
            )}
            <section className="card" aria-label="Intraday setups">
              <div className="card-title">
                <h2>Intraday setups</h2>
                <ExperimentalBadge />
                <span className="chip">
                  {r.playbook.trades} closed · total {r.playbook.total_r} R
                </span>
              </div>
              {r.signals.length === 0 ? (
                <p className="empty">No setups yet.</p>
              ) : (
                <div className="table-wrap">
                  <table className="table">
                    <thead>
                      <tr>
                        <th>Symbol</th>
                        <th>Direction</th>
                        <th>Given</th>
                        <th>Entry · stop · targets</th>
                        <th>Result</th>
                      </tr>
                    </thead>
                    <tbody className="num">
                      {r.signals.map((s) => (
                        <tr key={`${s.symbol}:${s.bar_ts}`}>
                          <td>{s.symbol}</td>
                          <td>{s.action}</td>
                          <td>{time(s.given_at)}</td>
                          <td>
                            {s.entry_zone ? `${price(s.entry_zone[0])}–${price(s.entry_zone[1])}` : "–"}
                            {s.stop_loss !== null && ` · ${price(s.stop_loss)}`}
                            {s.take_profit_1 !== null && ` · ${price(s.take_profit_1)}`}
                            {s.take_profit_2 !== null && ` / ${price(s.take_profit_2)}`}
                          </td>
                          <td className={tone(s.r)}>
                            {OUTCOME[s.outcome ?? "OPEN"] ?? s.outcome}
                            {s.r !== null && ` (${s.r > 0 ? "+" : ""}${s.r.toFixed(2)} R)`}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
              <p className="muted small">
                R = result in multiples of the risk taken (entry to stop). Half is sold at target 1 and the stop on the
                rest moves to the entry.
              </p>
            </section>
          </>
        )}
      </main>
    </div>
  );
}
