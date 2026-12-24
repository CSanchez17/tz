import { useEffect, useState, type FormEvent } from "react";
import { api, type Portfolio as Data } from "../api";
import { price } from "../format";
import { VerdictBadge } from "./VerdictBox";

interface Props {
  symbols: string[];
  refreshKey: number;
  onOpenChart: (symbol: string) => void;
  onLoaded: (data: Data) => void;
}

const signed = (n: number) => `${n >= 0 ? "+" : ""}${n.toLocaleString("en-US", { maximumFractionDigits: 2 })}`;

function AgainstIndex({ b }: { b: NonNullable<Data["benchmark"]> }) {
  const ahead = b.difference >= 0;
  return (
    <section className="card wide-card" aria-label="You against the S&P 500">
      <div className="card-title">
        <h2>You against the S&amp;P 500</h2>
      </div>
      <p>
        You are{" "}
        <b className={ahead ? "up" : "down"}>
          {price(Math.abs(b.difference))} {b.currency} {ahead ? "ahead of" : "behind"}
        </b>{" "}
        an S&amp;P 500 fund bought with the same money on the same days.
      </p>
      <div className="regime-stats">
        <div>
          <span className="muted small">You put in</span>
          <b>{price(b.invested)}</b>
        </div>
        <div>
          <span className="muted small">Your positions now</span>
          <b>
            {price(b.value)} ({signed(b.pct)}%)
          </b>
        </div>
        <div>
          <span className="muted small">The S&amp;P 500 fund now</span>
          <b>
            {price(b.index_value)} ({signed(b.index_pct)}%)
          </b>
        </div>
      </div>
      <p className="muted small">
        In {b.currency}, with the exchange rate of each day. Without dividends and fees on both sides. Only what you still
        own counts, not what you sold.
        {b.left_out > 0 &&
          ` Left out: ${b.left_out} position${b.left_out > 1 ? "s" : ""} without a price or a usable buy date.`}
      </p>
    </section>
  );
}

export default function Portfolio({ symbols, refreshKey, onOpenChart, onLoaded }: Props) {
  const [data, setData] = useState<Data | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [form, setForm] = useState({ symbol: "", quantity: "", entry_price: "", opened_at: "" });
  const [saving, setSaving] = useState(false);
  const [reload, setReload] = useState(0);

  useEffect(() => {
    let cancelled = false;
    api
      .positions()
      .then((d) => {
        if (cancelled) return;
        setData(d);
        setError(null);
        onLoaded(d);
      })
      .catch((e: Error) => !cancelled && setError(e.message));
    return () => {
      cancelled = true;
    };
  }, [refreshKey, reload, onLoaded]);

  const symbol = form.symbol || symbols[0] || "";
  const personal = data?.personal_advice !== false;

  const add = async (e: FormEvent) => {
    e.preventDefault();
    setSaving(true);
    try {
      await api.addPosition({
        symbol,
        quantity: Number(form.quantity),
        entry_price: Number(form.entry_price),
        opened_at: form.opened_at || null,
      });
      setForm({ symbol, quantity: "", entry_price: "", opened_at: "" });
      setReload((n) => n + 1);
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setSaving(false);
    }
  };

  const saveTarget = async (sym: string, value: string) => {
    const n = value.trim() === "" ? null : Number(value);
    if (n !== null && (Number.isNaN(n) || n < 0 || n > 100)) return;
    try {
      await api.setTarget(sym, n || null);
      setReload((k) => k + 1);
    } catch (err) {
      setError((err as Error).message);
    }
  };

  const remove = async (id: number, symbol: string) => {
    if (!window.confirm(`Remove the ${symbol} position? This cannot be undone.`)) return;
    try {
      await api.deletePosition(id);
      setReload((n) => n + 1);
    } catch (err) {
      setError((err as Error).message);
    }
  };

  return (
    <main className="analysis" aria-label="Portfolio">
      <div className="card wide-card">
        <div className="card-title">
          <h2>My positions</h2>
          {data && <span className="chip">{data.positions.length}</span>}
        </div>
        <p className="muted">
          Enter what you own. Each position gets its profit or loss
          {personal && " and what the daily rules say to do with it: keep, sell below a price, or consider selling"}. Stored only in your local database; nothing is sent to a broker.
        </p>
        <form className="position-form" onSubmit={add} aria-label="Add position">
          <label>
            Symbol
            <select value={symbol} onChange={(e) => setForm({ ...form, symbol: e.target.value })}>
              {symbols.map((s) => (
                <option key={s}>{s}</option>
              ))}
            </select>
          </label>
          <label>
            Quantity
            <input
              type="number"
              step="any"
              min="0"
              required
              value={form.quantity}
              onChange={(e) => setForm({ ...form, quantity: e.target.value })}
            />
          </label>
          <label>
            Buy price
            <input
              type="number"
              step="any"
              min="0"
              required
              value={form.entry_price}
              onChange={(e) => setForm({ ...form, entry_price: e.target.value })}
            />
          </label>
          <label>
            Bought on
            <input type="date" value={form.opened_at} onChange={(e) => setForm({ ...form, opened_at: e.target.value })} />
          </label>
          <button className="primary" type="submit" disabled={saving || !symbol}>
            Add position
          </button>
        </form>
        {error && <p className="error">{error}</p>}
        {!data && !error && <p className="muted">Loading positions…</p>}
        {data && data.positions.length === 0 && <p className="muted">No positions yet. Add the first one above.</p>}
        {data && data.positions.length > 0 && (
          <div className="table-wrap">
            <table className="table positions-table" aria-label="Positions">
              <thead>
                <tr>
                  <th>Symbol</th>
                  <th>Quantity</th>
                  <th>Buy price</th>
                  <th>Last</th>
                  <th>Value</th>
                  <th>Profit / loss</th>
                  {personal && <th>What to do</th>}
                  {personal && <th>Exit plan</th>}
                  <th />
                </tr>
              </thead>
              <tbody>
                {data.positions.map((p) => (
                  <tr key={p.id} data-testid={`position-${p.symbol}`}>
                    <td>
                      <button className="link-plain" onClick={() => onOpenChart(p.symbol)}>
                        <strong>{p.symbol}</strong>
                      </button>
                      <div className="muted small">
                        {p.name !== p.symbol ? `${p.name} · ` : ""}
                        {p.currency}
                      </div>
                    </td>
                    <td data-label="Quantity" className="num">{p.quantity}</td>
                    <td data-label="Buy price" className="num">{price(p.entry_price)}</td>
                    <td data-label="Last" className="num">{p.last !== null ? price(p.last) : "–"}</td>
                    <td data-label="Value" className="num">{p.value !== null ? price(p.value) : "–"}</td>
                    <td data-label="Profit / loss" className={`num ${p.pnl !== null && p.pnl >= 0 ? "up" : "down"}`}>
                      {p.pnl !== null ? `${signed(p.pnl)} (${signed(p.pnl_pct ?? 0)}%)` : "–"}
                    </td>
                    {personal && (
                      <td data-label="What to do" className="advice">
                        {p.action && <VerdictBadge action={p.action} />} <span>{p.advice}</span>
                      </td>
                    )}
                    {personal && (
                      <td data-label="Exit plan" className="exit-plan num" data-testid={`plan-${p.symbol}`}>
                        {p.plan ? (
                          <>
                            <span className={`badge plan-${p.plan.action.toLowerCase().replace(" ", "")}`}>{p.plan.action}</span>
                            <div>
                              Stop <b>{price(p.plan.stop)}</b> · Target 1 <b>{price(p.plan.target_1)}</b> · Target 2{" "}
                              <b>{price(p.plan.target_2)}</b>
                            </div>
                            <div className="small muted">{p.plan.text}</div>
                          </>
                        ) : (
                          "–"
                        )}
                      </td>
                    )}
                    <td>
                      <button className="link" aria-label={`Remove ${p.symbol} position`} onClick={() => remove(p.id, p.symbol)}>
                        Remove
                      </button>
                    </td>
                  </tr>
                ))}
                {data.totals.map((t) => (
                  <tr key={t.currency} className="muted totals">
                    <td>Total {t.currency}</td>
                    <td />
                    <td className="num" data-label="Paid">{price(t.cost)}</td>
                    <td />
                    <td className="num" data-label="Value">{price(t.value)}</td>
                    <td data-label="Profit / loss" className={`num ${t.pnl >= 0 ? "up" : "down"}`}>
                      {signed(t.pnl)} ({signed(t.pnl_pct ?? 0)}%)
                    </td>
                    <td colSpan={personal ? 3 : 1} />
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
      {data?.benchmark && <AgainstIndex b={data.benchmark} />}
      {data?.allocation && data.positions.length > 0 && (
        <div className="card wide-card">
          <div className="card-title">
            <h2>Allocation and rebalancing</h2>
          </div>
          <p className="muted">
            Set a target share for each holding. When one drifts more than ±{data.allocation.band_pp} percentage points from
            its target (for example after a rally), trim the excess or top it up. Values in{" "}
            {data.allocation.base_currency} at today's exchange rate; total {price(data.allocation.total)}{" "}
            {data.allocation.base_currency}.
          </p>
          <div className="table-wrap">
            <table className="table allocation-table" aria-label="Allocation">
              <thead>
                <tr>
                  <th>Symbol</th>
                  <th>Value</th>
                  <th>Weight</th>
                  <th>Target %</th>
                  <th>Rebalance</th>
                </tr>
              </thead>
              <tbody>
                {data.allocation.rows.map((r) => (
                  <tr key={r.symbol} data-testid={`alloc-${r.symbol}`} className={`alloc-${r.status}`}>
                    <td>
                      <strong>{r.symbol}</strong>
                    </td>
                    <td className="num">{price(r.value)}</td>
                    <td className="num">{r.weight_pct.toFixed(1)}%</td>
                    <td>
                      <input
                        type="number"
                        min="0"
                        max="100"
                        step="any"
                        aria-label={`Target % for ${r.symbol}`}
                        defaultValue={r.target_pct ?? ""}
                        onBlur={(e) => {
                          if (e.target.value !== String(r.target_pct ?? "")) saveTarget(r.symbol, e.target.value);
                        }}
                        onKeyDown={(e) => e.key === "Enter" && (e.target as HTMLInputElement).blur()}
                      />
                    </td>
                    <td className="advice">{r.text}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}
    </main>
  );
}
