import { useState, type FormEvent } from "react";
import type { AnalysisRow, Holding } from "../api";
import { price, time } from "../format";
import { signed, tone, type usePractice } from "../practice";
import { PERIOD, play, type Holdings } from "../round";

type Account = ReturnType<typeof usePractice>;

/** What the credits are worth, and the switch for auto mode. */
export function CreditsBar({ account }: { account: Account }) {
  const { data, error, busy, setAuto } = account;
  return (
    <div className="credits num" data-testid="credits">
      <div>
        <small className="muted">Your credits{data && ` (pretend ${data.currency})`}</small>
        {data ? (
          <span>
            <b data-testid="credits-total">{price(data.total)}</b>{" "}
            <span className={tone(data.pnl)}>{signed(data.pnl_pct)}%</span>
            <small className="muted"> · {price(data.cash)} free</small>
          </span>
        ) : (
          <span className="muted">…</span>
        )}
      </div>
      <button role="switch" aria-checked={data?.auto ?? false} disabled={busy || !data} onClick={() => setAuto(!data!.auto)}>
        <i aria-hidden="true" /> Auto mode
      </button>
      {data?.auto && (
        <small className="muted">The app trades by the move you follow, an equal part for each asset, while its exchange is open.</small>
      )}
      {error && <small className="error" role="alert">{error}</small>}
    </div>
  );
}

/** Buy and sell the open asset with credits, or what auto mode does with it. */
export function TradeBox({ symbol, row, followed, account }: { symbol: string; row?: AnalysisRow; followed: Holding; account: Account }) {
  const { data, busy, send } = account;
  const [amount, setAmount] = useState("1000");
  if (!data) return null;
  const held = data.holdings.find((h) => h.symbol === symbol);
  const move = held && play(row, [{ symbol }] as Holdings, followed);
  const buy = (e: FormEvent) => {
    e.preventDefault();
    send({ symbol, side: "BUY", amount: Number(amount) });
  };
  return (
    <div className="trade-box num" data-testid="trade-box">
      <small>
        {held ? (
          <>
            Credits in it: <b>{price(held.value ?? held.cost)}</b>{" "}
            {held.pnl_pct !== null && <span className={tone(held.pnl)}>{signed(held.pnl_pct)}%</span>}
            {move && ` · ${PERIOD[followed].name}: ${move.move.toLowerCase()}`}
          </>
        ) : (
          <span className="muted">No credits in {symbol}</span>
        )}
      </small>
      {data.auto ? (
        <small className="muted">Auto mode follows {PERIOD[followed].name} here.</small>
      ) : (
        <>
          <form onSubmit={buy} aria-label="Buy with credits">
            <input type="number" min="1" step="any" required value={amount} aria-label={`Amount in ${data.currency}`} onChange={(e) => setAmount(e.target.value)} />
            <button type="submit" disabled={busy}>Buy</button>
          </form>
          {held && (
            <div>
              <button disabled={busy} onClick={() => send({ symbol, side: "SELL", share: 0.5 })}>Sell half</button>
              <button disabled={busy} onClick={() => send({ symbol, side: "SELL", share: 1 })}>Sell all</button>
            </div>
          )}
        </>
      )}
    </div>
  );
}

/** What the credits are in, and every trade with who made it and why. */
export function Trades({ account, onSelect }: { account: Account; onSelect: (symbol: string) => void }) {
  const { data } = account;
  if (!data) return <p className="muted">Loading…</p>;
  return (
    <div className="trades num" role="region" aria-label="Your trades">
      <h3>In your account</h3>
      {data.holdings.length === 0 && <p className="muted small">Only free credits.</p>}
      <ul aria-label="Assets in your account">
        {data.holdings.map((h) => (
          <li key={h.symbol}>
            <span><button className="link" onClick={() => onSelect(h.symbol)}>{h.symbol}</button></span>
            <span>{price(h.value ?? h.cost)}</span>
            <span className={tone(h.pnl)}>{h.pnl === null ? "–" : `${signed(h.pnl)} (${signed(h.pnl_pct!)}%)`}</span>
          </li>
        ))}
      </ul>
      <h3>All trades</h3>
      {data.trades.length === 0 && <p className="muted small">No trades yet. Buy from a card, or turn on auto mode.</p>}
      <ul aria-label="All trades">
        {data.trades.map((t) => (
          <li key={t.id}>
            <span>
              <b className={t.side === "BUY" ? "up" : "down"}>{t.side === "BUY" ? "Bought" : "Sold"}</b>{" "}
              <button className="link" onClick={() => onSelect(t.symbol)}>{t.symbol}</button>
            </span>
            <span>{price(t.amount)}</span>
            <span className={tone(t.result)}>{t.result !== null && `${signed(t.result)} (${signed(t.result_pct!)}%)`}</span>
            <small className="muted">{time(t.at)} · at {price(t.price)} · {t.reason ? `App, ${t.reason}` : "by you"}</small>
          </li>
        ))}
      </ul>
    </div>
  );
}
