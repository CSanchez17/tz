import { useEffect, useState } from "react";
import { api, type StrategyBacktest as Result } from "../api";

const pct = (x: number | null) => (x === null ? "–" : `${x.toFixed(1)}%`);

export default function StrategyBacktest({ symbols }: { symbols: string[] }) {
  const [symbol, setSymbol] = useState(symbols[0] ?? "");
  const [rows, setRows] = useState<Result[] | null>(null);
  const [cost, setCost] = useState<number | null>(null);
  const [note, setNote] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!symbol && symbols[0]) setSymbol(symbols[0]);
  }, [symbols, symbol]);

  useEffect(() => {
    if (!symbol) return;
    let cancelled = false;
    setRows(null);
    api
      .strategyBacktest(symbol)
      .then((r) => {
        if (cancelled) return;
        setRows(r.results);
        setNote(r.note);
        setCost(r.cost_bps_per_side);
        setError(null);
      })
      .catch((e: Error) => !cancelled && setError(e.message));
    return () => {
      cancelled = true;
    };
  }, [symbol]);

  return (
    <div className="card wide-card" aria-label="Strategy backtest">
      <div className="card-title">
        <h2>Strategy backtest (daily)</h2>
        <select value={symbol} onChange={(e) => setSymbol(e.target.value)} aria-label="Backtest symbol">
          {symbols.map((s) => (
            <option key={s}>{s}</option>
          ))}
        </select>
      </div>
      {error && <p className="error">{error}</p>}
      {!rows && !error && <p className="muted">Running backtest…</p>}
      {rows && rows.length === 0 && <p className="muted">{note ?? "No backtest results."}</p>}
      {rows && rows.length > 0 && (
        <>
          <table className="table num">
            <thead>
              <tr>
                <th>Strategy</th>
                <th>Return</th>
                <th>CAGR</th>
                <th>Max drawdown</th>
                <th>Closed trades</th>
                <th>Win rate</th>
                <th>Time in market</th>
              </tr>
            </thead>
            <tbody>
              {rows.map((r) => (
                <tr key={r.id}>
                  <td>{r.name}</td>
                  <td className={r.return_pct >= r.buy_hold_return_pct ? "up" : "down"}>{pct(r.return_pct)}</td>
                  <td>{pct(r.cagr_pct)}</td>
                  <td>{pct(r.max_drawdown_pct)}</td>
                  <td>{r.trades}{r.open_trade ? " + 1 open" : ""}</td>
                  <td>{r.win_rate === null ? "–" : pct(r.win_rate * 100)}</td>
                  <td>{pct(r.exposure_pct)}</td>
                </tr>
              ))}
              <tr className="muted">
                <td>Buy and hold</td>
                <td>{pct(rows[0].buy_hold_return_pct)}</td>
                <td />
                <td>{pct(rows[0].buy_hold_max_drawdown_pct)}</td>
                <td colSpan={3} />
              </tr>
            </tbody>
          </table>
          <p className="muted small">
            {rows[0].period[0]} to {rows[0].period[1]}, trades at the daily close, {cost} bps cost per side. Green =
            beat buy and hold. Past results on one symbol are not a forecast; prefer strategies that cut drawdowns
            without giving up most of the return.
          </p>
        </>
      )}
    </div>
  );
}
