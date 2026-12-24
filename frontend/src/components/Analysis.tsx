import { Fragment, useEffect, useState } from "react";
import { api, type AnalysisRow, type NewsSignal } from "../api";
import MarketCalendar from "./MarketCalendar";
import MarketMood from "./MarketMood";
import MarketRegime from "./MarketRegime";
import { day, price } from "../format";
import { NewsSignalBox, SignalBadge } from "./NewsMark";
import Sparkline from "./Sparkline";
import type { HoldingOf } from "../round";
import VerdictBox, { VerdictBadge, VERDICT_MEANING } from "./VerdictBox";

/** "SELL: RSI(2) pullback (Connors)" -> a small "SELL today · RSI(2) pullback" tag next to the verdict. The verdict
 * itself follows the trend rules; a same-day signal of one rule is shown here so the row doesn't read HOLD alone. */
function TodayMarker({ text }: { text: string }) {
  const [action, rule = ""] = text.split(": ");
  return (
    <span className={`today-marker ${action === "SELL" ? "down" : "up"}`} title={`${text} on the last close`}>
      {action} today · {rule.split(" (")[0]}
    </span>
  );
}

const COLUMNS: [string, string][] = [
  ["trend_sma200", "Trend 200d"],
  ["tsmom_12m", "Momentum 12m"],
  ["donchian_55_20", "Breakout 55/20"],
  ["rsi2_meanrev", "RSI(2) dip"],
];

interface Props {
  refreshKey: number;
  holdingOf: HoldingOf;
  onOpenChart: (symbol: string) => void;
}

export default function Analysis({ refreshKey, holdingOf, onOpenChart }: Props) {
  const [rows, setRows] = useState<AnalysisRow[] | null>(null);
  const [news, setNews] = useState<Record<string, NewsSignal | null>>({});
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
    api // on its own: the news can take longer than the prices
      .newsSignals()
      .then((n) => !cancelled && setNews(n))
      .catch(() => {}); // extra information only
    return () => {
      cancelled = true;
    };
  }, [refreshKey]);

  return (
    <main className="analysis" aria-label="Analysis">
      <MarketRegime refreshKey={refreshKey} />
      <MarketMood refreshKey={refreshKey} />
      <MarketCalendar refreshKey={refreshKey} />
      <div className="card wide-card all-symbols">
        <div className="card-title">
          <h2>Technical analysis · all symbols</h2>
          {rows && <span className="chip">{rows.length}</span>}
        </div>
        <p className="muted">
          <b>What to do</b> sums up four researched daily strategies on the last closed day: <b>BUY / HOLD</b> (3-4
          rules long, trend up), <b>HOLD</b> (2 long: keep, don't add), <b>WAIT</b> (1 long: don't buy more, keep what you own),{" "}
          <b>STAY OUT</b> (none long: sell). Click a row for the reason and the exact prices that would trigger the next buy or
          sell and the headlines behind the <b>News</b> mark, or "Chart" for the full chart. Updated once a day after the close. Not investment advice; compare each symbol on the Performance tab.
        </p>
        {error && <p className="error">{error}</p>}
        {!rows && !error && <p className="muted">Loading the analysis for every symbol…</p>}
        {rows && (
          <div className="table-wrap">
            <table className="table analysis-table" aria-label="Strategy overview">
              <thead>
                <tr>
                  <th>Symbol</th>
                  <th className="wide-only">6 months</th>
                  <th className="num">Close</th>
                  <th>What to do</th>
                  <th className="wide-only" title="Good or bad news of the last days. Not part of the advice.">News</th>
                  {COLUMNS.map(([id, label]) => (
                    <th key={id} className="wide-only">{label}</th>
                  ))}
                  <th className="wide-only">Long</th>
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
                        <td className="wide-only">{r.spark && <Sparkline values={r.spark} />}</td>
                        <td className="num">
                          {r.close !== undefined ? price(r.close) : "–"}
                          {r.close !== undefined && <div className="muted small">{r.currency}{r.bar_ts ? ` · ${day(r.bar_ts)}` : ""}</div>}
                        </td>
                        {r.error ? (
                          <td colSpan={COLUMNS.length + 3} className="error">
                            No data: {r.error}
                          </td>
                        ) : (
                          <>
                            <td>
                              {r.verdict && (
                                <>
                                  <VerdictBadge action={r.verdict.action} />
                                  <div className="muted small">{VERDICT_MEANING[r.verdict.action]}</div>
                                </>
                              )}
                              {r.verdict?.today.map((t) => (
                                <TodayMarker key={t} text={t} />
                              ))}
                              {r.test_signal?.in_position && (
                                <span className="today-marker muted" title="A signal on trial. It is not part of the advice.">
                                  Test: deep fall
                                </span>
                              )}
                              {r.dip_test && (
                                <span className="today-marker muted" title="A signal on trial. It is not part of the advice.">
                                  Test: dip trade
                                </span>
                              )}
                            </td>
                            <td className="wide-only" data-testid={`news-${r.symbol}`}>
                              <SignalBadge signal={news[r.symbol]} />
                            </td>
                            {COLUMNS.map(([id]) => {
                              const s = byId[id];
                              return (
                                <td key={id} className="wide-only">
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
                            <td className="num wide-only">{r.ready_count ? `${r.long_count}/${r.ready_count}` : "–"}</td>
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
                          <td colSpan={COLUMNS.length + 7}>
                            {r.verdict && (
                              <VerdictBox verdict={r.verdict} holdingTimes={r.holding_times} holding={holdingOf[r.symbol]} currency={r.currency} asOf={r.bar_ts ? `${day(r.bar_ts)} close` : undefined} saved={r.stale} estimated={r.estimated_days} />
                            )}
                            <NewsSignalBox signal={news[r.symbol]} />
                            <ul className="guidance" aria-label={`What to do: ${r.symbol}`}>
                              {r.strategies.map((s) => (
                                <li key={s.id}>
                                  <span className={`badge action-${s.action.toLowerCase()}`}>{s.ready ? s.action : "N/A"}</span>{" "}
                                  <strong>{s.name}:</strong> <span className="num">{s.guidance}</span>
                                </li>
                              ))}
                              {r.test_signal?.in_position && (
                                <li>
                                  <span className="badge">TEST</span> <strong>Deep fall:</strong>{" "}
                                  <span className="num">
                                    Would own it{r.test_signal.since ? ` since ${day(r.test_signal.since)}` : ""}, until the
                                    14-day RSI closes above 50 (now {r.test_signal.rsi.toFixed(0)}). On trial, not part of the
                                    advice above.
                                  </span>
                                </li>
                              )}
                              {r.combined_test && (
                                <li>
                                  <span className="badge">TEST</span> <strong>Combined signal:</strong>{" "}
                                  <span className="num">{r.combined_test.text} On trial, not part of the advice above.</span>
                                </li>
                              )}
                              {r.dip_test && (
                                <li>
                                  <span className="badge">TEST</span> <strong>Dip trade:</strong>{" "}
                                  <span className="num">{r.dip_test} On trial, not part of the advice above.</span>
                                </li>
                              )}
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
