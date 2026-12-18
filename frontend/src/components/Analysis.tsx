import { Fragment, useEffect, useState } from "react";
import { api, type AnalysisRow } from "../api";
import { day, price } from "../format";

const COLUMNS: [string, string][] = [
  ["trend_sma200", "Trend 200d"],
  ["tsmom_12m", "Momentum 12m"],
  ["donchian_55_20", "Breakout 55/20"],
  ["rsi2_meanrev", "RSI(2) dip"],
];

interface Props {
  refreshKey: number;
  onOpenChart: (symbol: string) => void;
}

function consensus(r: AnalysisRow): string {
  if (!r.strategies || !r.ready_count) return "–";
  return `${r.long_count}/${r.ready_count} long`;
}

export default function Analysis({ refreshKey, onOpenChart }: Props) {
  const [rows, setRows] = useState<AnalysisRow[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [open, setOpen] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;
    api
      .analysis()
      .then((r) => {
        if (cancelled) return;
        setRows(r);
        setError(null);
      })
      .catch((e: Error) => !cancelled && setError(e.message));
    return () => {
      cancelled = true;
    };
  }, [refreshKey]);

  return (
    <main className="analysis" aria-label="Analysis">
      <div className="card wide-card">
        <div className="card-title">
          <h2>Technical analysis · all symbols</h2>
          {rows && <span className="chip">{rows.length}</span>}
        </div>
        <p className="muted">
          Four researched daily strategies on the last closed daily bar. <b>BUY</b> / <b>SELL</b>: the strategy changed
          state on that bar (an alert is sent). <b>HOLD</b>: stay long. <b>WAIT</b>: stay out. Click a row for what to do
          and the exact price levels. A BUY means the rule's conditions are met, not that it will beat buy and hold;
          compare on the Performance tab.
        </p>
        {error && <p className="error">{error}</p>}
        {!rows && !error && <p className="muted">Loading the analysis for every symbol…</p>}
        {rows && (
          <div className="table-wrap">
            <table className="table analysis-table" aria-label="Strategy overview">
              <thead>
                <tr>
                  <th>Symbol</th>
                  <th className="num">Close</th>
                  {COLUMNS.map(([id, label]) => (
                    <th key={id}>{label}</th>
                  ))}
                  <th>Consensus</th>
                  <th />
                </tr>
              </thead>
              <tbody>
                {rows.map((r) => {
                  const byId = Object.fromEntries((r.strategies ?? []).map((s) => [s.id, s]));
                  const expanded = open === r.symbol;
                  return (
                    <Fragment key={r.symbol}>
                      <tr
                        data-testid={`analysis-${r.symbol}`}
                        className={`clickable ${expanded ? "selected" : ""}`}
                        onClick={() => setOpen(expanded ? null : r.symbol)}
                        aria-expanded={expanded}
                      >
                        <td>
                          <strong>{r.symbol}</strong>
                          <div className="muted small">
                            {r.name !== r.symbol ? `${r.name} · ` : ""}
                            {r.exchange}
                          </div>
                        </td>
                        <td className="num">
                          {r.close !== undefined ? price(r.close) : "–"}
                          {r.close !== undefined && <div className="muted small">{r.currency}{r.bar_ts ? ` · ${day(r.bar_ts)}` : ""}</div>}
                        </td>
                        {r.error ? (
                          <td colSpan={COLUMNS.length + 1} className="error">
                            No data: {r.error}
                          </td>
                        ) : (
                          <>
                            {COLUMNS.map(([id]) => {
                              const s = byId[id];
                              return (
                                <td key={id}>
                                  {s && (
                                    <span
                                      className={`badge action-${s.action.toLowerCase()} ${s.ready ? "" : "faded"}`}
                                      title={s.guidance}
                                    >
                                      {s.ready ? s.action : "N/A"}
                                    </span>
                                  )}
                                </td>
                              );
                            })}
                            <td className="num">{consensus(r)}</td>
                          </>
                        )}
                        <td>
                          <button
                            className="link"
                            onClick={(e) => {
                              e.stopPropagation();
                              onOpenChart(r.symbol);
                            }}
                          >
                            Chart
                          </button>
                        </td>
                      </tr>
                      {expanded && r.strategies && (
                        <tr className="details-row">
                          <td colSpan={COLUMNS.length + 4}>
                            <ul className="guidance" aria-label={`What to do: ${r.symbol}`}>
                              {r.strategies.map((s) => (
                                <li key={s.id}>
                                  <span className={`badge action-${s.action.toLowerCase()}`}>{s.ready ? s.action : "N/A"}</span>{" "}
                                  <strong>{s.name}:</strong> <span className="num">{s.guidance}</span>
                                </li>
                              ))}
                            </ul>
                          </td>
                        </tr>
                      )}
                    </Fragment>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </main>
  );
}
