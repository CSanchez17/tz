import { useEffect, useState } from "react";
import { api, type Simulation as Data, type SimulatedAccount } from "../api";
import { price, time } from "../format";
import { HOLDING_TIMES, PERIOD } from "../round";

const pct = (x: number | null) => (x === null ? "–" : `${x > 0 ? "+" : ""}${x.toFixed(2)}%`);
const tone = (x: number | null) => (x === null || x === 0 ? "" : x > 0 ? "up" : "down");
const gain = (value: number, start: number) => (value / start - 1) * 100;
const STATE: Record<SimulatedAccount["state"], string> = {
  waiting: "starts when the exchange is open",
  invested: "invested",
  half: "half invested",
  cash: "in cash",
};

/** 1,000 of pretend money per asset and holding time that follows the moves of the Game page. */
export default function Simulation() {
  const [data, setData] = useState<Data | null>(null);
  useEffect(() => {
    const load = () => api.simulation().then(setData).catch(() => undefined); // off in the multi-user edition
    load();
    const timer = setInterval(load, 120_000);
    return () => clearInterval(timer);
  }, []);
  if (!data) return null;
  const currency = Object.fromEntries(data.accounts.map((a) => [a.symbol, a.currency]));
  return (
    <section className="card paper-card" aria-label="The app trades">
      <div className="card-title">
        <h2>The app trades: {data.start_value.toLocaleString("en-US")} per asset</h2>
      </div>
      <p className="muted small">
        Pretend money, no real orders. You do nothing here. Each asset has three accounts that follow its Day, Month and Year
        moves: buy at "can buy", sell at "sell", sell half at "keep only half", otherwise no change. Trades are made at the
        latest hourly price while the exchange is open and cost {data.cost_pct}% each. An index is traded as if you could buy
        it. Dividends and taxes are not counted. "Holding" is the same money invested once at the start of that account.
      </p>
      {data.totals.length > 0 && (
        <div className="table-wrap">
          <table className="table" aria-label="Simulation totals">
            <thead>
              <tr>
                <th>Follows</th>
                <th>Started with</th>
                <th>Worth now</th>
                <th>Result</th>
                <th>Holding</th>
              </tr>
            </thead>
            <tbody className="num">
              {data.totals.map((t) => (
                <tr key={`${t.holding}:${t.currency}`} data-testid={`sim-total-${t.holding}-${t.currency}`}>
                  <td>
                    <strong>{PERIOD[t.holding].name}</strong>
                    <div className="muted small">since {time(data.since[t.holding]!)}</div>
                  </td>
                  <td>
                    {price(t.start)} {t.currency}
                  </td>
                  <td>{price(t.value)}</td>
                  <td className={tone(gain(t.value, t.start))}>{pct(gain(t.value, t.start))}</td>
                  <td className={tone(gain(t.hold, t.start))}>{pct(gain(t.hold, t.start))}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      <div className="table-wrap">
        <table className="table" aria-label="Simulated accounts">
          <thead>
            <tr>
              <th>Asset</th>
              {HOLDING_TIMES.map((h) => (
                <th key={h}>{PERIOD[h].name}</th>
              ))}
            </tr>
          </thead>
          <tbody className="num">
            {data.accounts.map((a) => (
              <tr key={a.symbol} data-testid={`sim-${a.symbol}`}>
                <td>
                  <strong>{a.symbol}</strong>
                  <div className="muted small">{a.name}</div>
                </td>
                {HOLDING_TIMES.map((h) => {
                  const r = a.results[h];
                  return (
                    <td key={h} data-testid={`sim-${a.symbol}-${h}`}>
                      <span className={tone(r.return_pct)}>{pct(r.return_pct)}</span>
                      <div className="muted small">{STATE[r.state]}</div>
                      {r.hold_return_pct !== null && <div className="muted small">holding {pct(r.hold_return_pct)}</div>}
                    </td>
                  );
                })}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {data.trades.length === 0 ? (
        <p className="empty">No trades yet.</p>
      ) : (
        <div className="table-wrap">
          <table className="table" aria-label="Simulated trades">
            <thead>
              <tr>
                <th>When</th>
                <th>Asset</th>
                <th>Trade</th>
                <th>Why</th>
                <th>Result</th>
              </tr>
            </thead>
            <tbody className="num">
              {data.trades.map((t) => (
                <tr key={`${t.symbol}:${t.holding}:${t.at}`}>
                  <td>{time(t.at)}</td>
                  <td>
                    {t.symbol}
                    <div className="muted small">{PERIOD[t.holding].name}</div>
                  </td>
                  <td>
                    {t.side === "BUY" ? "Bought" : "Sold"} {price(t.amount)} {currency[t.symbol]} at {price(t.price)}
                  </td>
                  <td>{t.reason}</td>
                  <td className={tone(t.result_pct)}>{pct(t.result_pct)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </section>
  );
}
