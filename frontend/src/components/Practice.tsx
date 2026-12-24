import { useState, type FormEvent } from "react";
import { signed, tone, usePractice } from "../practice";
import { price, time } from "../format";

/** The user's account with pretend money: trades by hand, or by the app in auto mode. */
export default function Practice({ symbols }: { symbols: string[] }) {
  const { data, error, busy, send } = usePractice();
  const [chosen, setChosen] = useState("");
  const [amount, setAmount] = useState("1000");
  const symbol = chosen || symbols[0] || "";
  const buy = (e: FormEvent) => {
    e.preventDefault();
    send({ symbol, side: "BUY", amount: Number(amount) });
  };

  return (
    <section className="card paper-card" aria-label="Your trades">
      <div className="card-title">
        <h2>Your trades with pretend money</h2>
      </div>
      <p className="muted small">
        Buy and sell yourself without risk. No order goes to a broker. Trades use the latest hourly price, also while the
        exchange is closed{data && `, and cost ${data.cost_pct}% each`}. This is the same account as your credits on the Game page
        {data?.auto && ", where auto mode is on: the app trades, you can't"}.
      </p>
      {data && (
        <div className="tiles num">
          <div className="tile">
            <small>Worth now ({data.currency})</small>
            <strong data-testid="practice-total">{price(data.total)}</strong>
            <small>
              <span className={tone(data.pnl)}>
                {signed(data.pnl)} ({signed(data.pnl_pct)}%)
              </span>{" "}
              of {price(data.start_value)}
            </small>
          </div>
          <div className="tile">
            <small>Free to spend ({data.currency})</small>
            <strong data-testid="practice-cash">{price(data.cash)}</strong>
          </div>
        </div>
      )}
      <form className="position-form" onSubmit={buy} aria-label="Buy with pretend money">
        <label>
          Asset
          <select value={symbol} onChange={(e) => setChosen(e.target.value)}>
            {symbols.map((s) => (
              <option key={s}>{s}</option>
            ))}
          </select>
        </label>
        <label>
          Amount in {data?.currency ?? "EUR"}
          <input type="number" min="1" step="any" required value={amount} onChange={(e) => setAmount(e.target.value)} />
        </label>
        <button className="primary" type="submit" disabled={busy || data?.auto || !symbol}>
          Buy
        </button>
      </form>
      {error && <p className="error">{error}</p>}
      {data && data.holdings.length > 0 && (
        <div className="table-wrap">
          <table className="table" aria-label="Pretend holdings">
            <thead>
              <tr>
                <th>You hold</th>
                <th>Sell</th>
                <th>Price now</th>
                <th>Paid</th>
                <th>Worth now</th>
                <th>Profit / loss</th>
              </tr>
            </thead>
            <tbody className="num">
              {data.holdings.map((h) => (
                <tr key={h.symbol} data-testid={`practice-${h.symbol}`}>
                  <td>
                    <strong>{h.symbol}</strong>
                    <div className="muted small">{h.shares.toLocaleString("en-US", { maximumSignificantDigits: 5 })} units</div>
                  </td>
                  <td>
                    <button
                      disabled={busy || data.auto}
                      aria-label={`Sell half of ${h.symbol}`}
                      onClick={() => send({ symbol: h.symbol, side: "SELL", share: 0.5 })}
                    >
                      Half
                    </button>{" "}
                    <button
                      disabled={busy || data.auto}
                      aria-label={`Sell all of ${h.symbol}`}
                      onClick={() => send({ symbol: h.symbol, side: "SELL", share: 1 })}
                    >
                      All
                    </button>
                  </td>
                  <td>{h.last === null ? "–" : `${price(h.last)} ${h.currency}`}</td>
                  <td>{price(h.cost)}</td>
                  <td>{h.value === null ? "–" : price(h.value)}</td>
                  <td className={tone(h.pnl)}>{h.pnl === null ? "–" : `${signed(h.pnl)} (${signed(h.pnl_pct!)}%)`}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      {data && data.trades.length > 0 && (
        <div className="table-wrap">
          <table className="table" aria-label="Your pretend trades">
            <thead>
              <tr>
                <th>When</th>
                <th>Asset</th>
                <th>Trade</th>
                <th>By</th>
                <th>Result</th>
              </tr>
            </thead>
            <tbody className="num">
              {data.trades.map((t) => (
                <tr key={t.id}>
                  <td>{time(t.at)}</td>
                  <td>{t.symbol}</td>
                  <td>
                    {t.side === "BUY" ? "Bought" : "Sold"} {price(t.amount)} {data.currency} at {price(t.price)}
                  </td>
                  <td>{t.reason ? `App · ${t.reason}` : "You"}</td>
                  <td className={tone(t.result)}>
                    {t.result === null ? "–" : `${signed(t.result)} (${signed(t.result_pct!)}%)`}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </section>
  );
}
