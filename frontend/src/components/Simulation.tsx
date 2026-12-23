import { useEffect, useState } from "react";
import { api, type Simulation as Data } from "../api";
import { price, time } from "../format";

const pct = (x: number | null) => (x === null ? "–" : `${x > 0 ? "+" : ""}${x.toFixed(2)}%`);
const tone = (x: number | null) => (x === null || x === 0 ? "" : x > 0 ? "up" : "down");
const gain = (value: number, start: number) => (value / start - 1) * 100;

/** 1,000 of pretend money per asset that follows "What to do now". */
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
        {data.since && <span className="chip">since {time(data.since)}</span>}
      </div>
      <p className="muted small">
        Pretend money, no real orders. You do nothing here: each asset has its own account that follows "What to do now": it buys at BUY / HOLD,
        sells at STAY OUT and otherwise changes nothing. Trades are made at the latest hourly price while the exchange is
        open and cost {data.cost_pct}% each. An index is
        traded as if you could buy it. Dividends and taxes are not counted.
      </p>
      {data.totals.length > 0 && (
        <div className="tiles num">
          {data.totals.map((t) => (
            <div className="tile" key={t.currency} data-testid={`sim-total-${t.currency}`}>
              <small>
                Total {t.currency}, started with {price(t.start)}
              </small>
              <strong>{price(t.value)}</strong>
              <small>
                <span className={tone(gain(t.value, t.start))}>{pct(gain(t.value, t.start))}</span>, just holding{" "}
                {pct(gain(t.hold, t.start))}
              </small>
            </div>
          ))}
          <div className="tile">
            <small>Finished trades</small>
            <strong>{data.closed}</strong>
            <small>{data.closed ? `${data.won} with a profit` : "none sold yet"}</small>
          </div>
        </div>
      )}
      <div className="table-wrap">
        <table className="table" aria-label="Simulated accounts">
          <thead>
            <tr>
              <th>Asset</th>
              <th>Now</th>
              <th>Worth now</th>
              <th>Result</th>
              <th>Just holding</th>
            </tr>
          </thead>
          <tbody className="num">
            {data.accounts.map((a) => (
              <tr key={a.symbol} data-testid={`sim-${a.symbol}`}>
                <td>
                  <strong>{a.symbol}</strong>
                  <div className="muted small">{a.name}</div>
                </td>
                <td>
                  {a.state === "waiting" && "Starts when the exchange is open"}
                  {a.state === "invested" && `Invested since ${time(a.since!)}`}
                  {a.state === "cash" && "In cash, waits for BUY / HOLD"}
                </td>
                <td>{a.value === null ? "–" : `${price(a.value)} ${a.currency}`}</td>
                <td className={tone(a.return_pct)}>{pct(a.return_pct)}</td>
                <td className={tone(a.hold_return_pct)}>{pct(a.hold_return_pct)}</td>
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
                <tr key={`${t.symbol}:${t.at}`}>
                  <td>{time(t.at)}</td>
                  <td>{t.symbol}</td>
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
