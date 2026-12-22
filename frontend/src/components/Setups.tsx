import { useEffect, useState } from "react";
import { api, type Setup, type SetupResult, type Setups as Data } from "../api";
import { day, price } from "../format";
import Sparkline from "./Sparkline";

const KIND: Record<Setup["kind"], string> = { base: "Base", breakout: "Breakout", pivot: "Episodic pivot" };
const signed = (x: number | null, unit: string) => (x === null ? "–" : `${x > 0 ? "+" : ""}${x.toFixed(2)}${unit}`);
const tone = (x: number | null) => (x === null ? "" : x > 0 ? "up" : "down");

interface Props {
  watched: string[];
  onOpenChart: (symbol: string) => void;
  onChanged: () => Promise<void>;
}

/** Setups on trial from the daily scan of US stocks. Nothing here is part of the advice. */
export default function Setups({ watched, onOpenChart, onChanged }: Props) {
  const [data, setData] = useState<Data | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [adding, setAdding] = useState<string | null>(null);

  useEffect(() => {
    api.setups().then(setData).catch((e: Error) => setError(e.message));
  }, []);

  const chart = async (s: Setup) => {
    setError(null);
    if (!watched.includes(s.symbol)) {
      setAdding(s.symbol);
      try {
        await api.addSymbol(s.symbol, "STOCK", s.name);
        await onChanged();
      } catch (e) {
        setError((e as Error).message);
        return;
      } finally {
        setAdding(null);
      }
    }
    onOpenChart(s.symbol);
  };

  const stock = (s: Setup) => (
    <td>
      <strong>{s.symbol}</strong>
      <div className="muted small">{s.name}</div>
    </td>
  );
  const chartButton = (s: Setup) => (
    <td>
      <button className="link" onClick={() => chart(s)} disabled={adding !== null}>
        {adding === s.symbol ? "Adding…" : watched.includes(s.symbol) ? "Chart" : "Watch + chart"}
      </button>
    </td>
  );

  return (
    <main className="analysis" aria-label="Setups">
      <section className="card wide-card" aria-label="Setups on trial">
        <div className="card-title">
          <h2>Setups on trial · US stocks</h2>
          {data?.scan && data.scan.light !== null && (
            <span className={`badge ${data.scan.light ? "light-green" : "light-red"}`} data-testid="setups-light">
              Market light {data.scan.light ? "green" : "red"}
            </span>
          )}
        </div>
        <p>
          <b>Not advice. As fixed rules, these setups lost money in our test since 2005.</b> They are recorded here as
          pretend trades to see how they do from now on.
        </p>
        <p className="muted">
          After each US close the app searches the whole market for two setups of the trader Qullamaggie. A{" "}
          <b>breakout</b> is a strong stock that rests for some weeks and then closes above that range. An{" "}
          <b>episodic pivot</b> is a quiet stock that opens at least 10% higher on heavy volume. Each one is bought at the
          next open, on paper only.
        </p>
        {data?.scan && (
          <p className="muted small" data-testid="scan-info">
            Last scan: close of {day(data.scan.day)}, {data.scan.stocks.toLocaleString("en-US")} stocks.
          </p>
        )}
        {error && <p className="error">{error}</p>}
        {!data && !error && <p className="muted">Loading…</p>}
        {data && !data.scan && (
          <p className="empty">No scan yet. The first one starts a few minutes after the app and takes some minutes.</p>
        )}
      </section>

      {data?.scan && (
        <>
          <section className="card wide-card">
            <div className="card-title">
              <h2>Results so far</h2>
            </div>
            <p className="muted small">
              R is the amount risked: +1 R means the trade won as much as it could have lost at its first stop. A setup is
              worth keeping if it averages more than +0.10 R after {data.target} closed trades and beats random stocks
              bought on the same days.
            </p>
            <div className="table-wrap">
              <table className="table" aria-label="Setup results">
                <thead>
                  <tr>
                    <th>Bought</th>
                    <th>Closed</th>
                    <th>Still open</th>
                    <th>Won</th>
                    <th>Average</th>
                  </tr>
                </thead>
                <tbody className="num">
                  {data.results.map((r: SetupResult) => (
                    <tr key={`${r.kind}:${r.control}`} className={r.control ? "muted" : ""}>
                      <td>{r.control ? "Random stocks, same days" : r.name}</td>
                      <td>{r.control ? r.closed : `${r.closed} of ${data.target}`}</td>
                      <td>{r.open}</td>
                      <td>{r.win_rate === null ? "–" : `${Math.round(r.win_rate * 100)}%`}</td>
                      <td className={tone(r.average_r)}>{signed(r.average_r, " R")}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </section>

          <section className="card wide-card">
            <div className="card-title">
              <h2>Found in the last two weeks</h2>
              <span className="chip">{data.found.length}</span>
            </div>
            {data.found.length === 0 ? (
              <p className="empty">No breakout or episodic pivot.</p>
            ) : (
              <div className="table-wrap">
                <table className="table setups-table" aria-label="Setups found">
                  <thead>
                    <tr>
                      <th>Stock</th>
                      <th>3 months</th>
                      <th>Setup</th>
                      <th>Close that day</th>
                      <th>Volume</th>
                      <th>Market light</th>
                      <th />
                    </tr>
                  </thead>
                  <tbody className="num">
                    {data.found.map((s) => (
                      <tr key={s.id} data-testid={`found-${s.symbol}`}>
                        {stock(s)}
                        <td>
                          <Sparkline values={s.spark} />
                        </td>
                        <td>
                          {KIND[s.kind]}, {day(s.day)}
                          <div className="muted small">
                            {s.gap_pct !== null ? `opened ${s.gap_pct.toFixed(0)}% higher` : s.level !== null && `above ${price(s.level)}`}
                          </div>
                          {s.note && <div className="small setup-note">{s.note}</div>}
                        </td>
                        <td>{price(s.close)}</td>
                        <td>{s.volume === null ? "–" : `${s.volume.toFixed(1)}x usual`}</td>
                        <td>{s.light === null ? "–" : s.light ? "green" : "red"}</td>
                        {chartButton(s)}
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </section>

          <section className="card wide-card">
            <div className="card-title">
              <h2>Resting below their high</h2>
              <span className="chip">{data.bases.length}</span>
            </div>
            <p className="muted small">
              Strong stocks that could break out next. A close above the level would be recorded as a breakout.
            </p>
            {data.bases.length === 0 ? (
              <p className="empty">None today.</p>
            ) : (
              <div className="table-wrap">
                <table className="table setups-table" aria-label="Bases">
                  <thead>
                    <tr>
                      <th>Stock</th>
                      <th>3 months</th>
                      <th>Close</th>
                      <th>Breaks out above</th>
                      <th>Usual daily range</th>
                      <th />
                    </tr>
                  </thead>
                  <tbody className="num">
                    {data.bases.map((s) => (
                      <tr key={s.id} data-testid={`base-${s.symbol}`}>
                        {stock(s)}
                        <td>
                          <Sparkline values={s.spark} />
                        </td>
                        <td>{price(s.close)}</td>
                        <td>
                          {price(s.level!)}
                          <div className="muted small">+{((s.level! / s.close - 1) * 100).toFixed(1)}%</div>
                        </td>
                        <td>{s.range_pct.toFixed(1)}%</td>
                        {chartButton(s)}
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </section>

          <section className="card wide-card">
            <div className="card-title">
              <h2>Pretend trades</h2>
              <span className="chip">{data.trades.length}</span>
            </div>
            <p className="muted small">
              Bought at the next open. After four days in profit, 40% is sold and the stop moves to the entry. The rest is
              sold on a close below the 10-day average (breakouts) or the 20-day average (pivots). Costs of 0.1% per side
              are included.
            </p>
            {data.trades.length === 0 ? (
              <p className="empty">None yet. The first setup found starts the record.</p>
            ) : (
              <div className="table-wrap">
                <table className="table setups-table" aria-label="Setup trades">
                  <thead>
                    <tr>
                      <th>Stock</th>
                      <th>Setup</th>
                      <th>Bought</th>
                      <th>Now</th>
                      <th>Result</th>
                    </tr>
                  </thead>
                  <tbody className="num">
                    {data.trades.map((s) => (
                      <tr key={s.id} data-testid={`trade-${s.symbol}`}>
                        {stock(s)}
                        <td>{KIND[s.kind]}</td>
                        <td>
                          {day(s.entry_day!)} at {price(s.entry!)}
                        </td>
                        <td>
                          {s.closed
                            ? `ended ${day(s.last_day!)}`
                            : `${s.part_sold ? "40% sold" : "open"}, stop ${price(s.stop!)}`}
                        </td>
                        <td className={tone(s.result_r)}>
                          {signed(s.result_r, " R")}
                          <div className="small">
                            {signed(s.result_pct, "%")}
                            {!s.closed && " so far"}
                          </div>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </section>
        </>
      )}
    </main>
  );
}
