import { useEffect, useState } from "react";
import { api, type PatternEntry, type PatternExample, type PatternLibrary, type PatternPeriod, type PatternRow } from "../api";
import { lean, PATTERN_STATUS, patternText, savedNote } from "../chart/patterns";
import { SAVED_RETRY_MS } from "../chart/usePatterns";
import PatternBackground from "./PatternBackground";
import PatternChart from "./PatternChart";

const PERIODS: [PatternPeriod, string][] = [
  ["1h", "Hour"],
  ["1d", "Day"],
  ["1M", "Month"],
  ["1Y", "Year"],
];
const BIAS = { "1": "Bullish", "0": "Either way", "-1": "Bearish" } as const;
const tone = (n: number) => (n > 0 ? "up" : n < 0 ? "down" : "neutral");
const arrow = (n: number) => (n > 0 ? "▲" : n < 0 ? "▼" : "◆");

interface Props {
  onOpenChart: (symbol: string, view: PatternPeriod) => void;
}

/** Real past cases of one pattern on the watched symbols, loaded when opened. */
function RealExamples({ entry }: { entry: PatternEntry }) {
  const [cases, setCases] = useState<PatternExample[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const load = () => {
    if (cases) return;
    setError(null);
    api
      .patternExamples(entry.id)
      .then(setCases)
      .catch((e: Error) => setError(e.message));
  };
  return (
    <details onToggle={(e) => e.currentTarget.open && load()}>
      <summary>Real examples from your watchlist</summary>
      {error && <p className="error">{error}</p>}
      {!cases && !error && <p className="muted">Searching…</p>}
      {cases?.length === 0 && <p className="muted">None in the saved daily prices of your symbols.</p>}
      {cases?.map((c) => (
        <figure key={c.symbol} data-testid="real-example">
          <figcaption>
            <b>{c.symbol}</b> · {c.pattern.start.slice(0, 10)} to {c.pattern.end.slice(0, 10)}
          </figcaption>
          <PatternChart example={c} label={`${entry.name} on ${c.symbol}`} />
          <p className="small">{patternText(c.pattern)}</p>
        </figure>
      ))}
    </details>
  );
}

function Evidence({ entry: { stats: s } }: { entry: PatternEntry }) {
  if (!s) return null;
  const gain = `${s.gain20 > 0 ? "+" : ""}${s.gain20.toFixed(1)}`;
  return (
    <p className="small muted" data-testid="pattern-stats">
      Tested on {s.cases.toLocaleString("en-US")} confirmed cases:{" "}
      {s.target !== undefined && `target reached in ${s.target}%, from random days in ${s.ordinary}%. `}
      After 20 days {gain} points against ordinary days{s.cases < 200 ? ". Too few cases to say more" : ""}.
    </p>
  );
}

/** Named chart patterns: what is open on the watchlist now, and the library with an example of each. */
export default function Patterns({ onOpenChart }: Props) {
  const [library, setLibrary] = useState<PatternLibrary | null>(null);
  const [rows, setRows] = useState<PatternRow[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [group, setGroup] = useState("all");

  useEffect(() => {
    api.patternLibrary().then(setLibrary).catch((e: Error) => setError(e.message));
    let stopped = false;
    let timer = 0;
    const load = () =>
      api
        .watchlistPatterns()
        .then((next) => {
          if (stopped) return;
          setRows(next);
          if (next.some((r) => Object.keys(r.saved_until).length)) timer = window.setTimeout(load, SAVED_RETRY_MS);
        })
        .catch((e: Error) => !stopped && setError(e.message));
    load();
    return () => {
      stopped = true;
      window.clearTimeout(timer);
    };
  }, []);

  const shown = library?.entries.filter((e) => group === "all" || e.group === group) ?? [];
  return (
    <main className="analysis patterns" aria-label="Patterns">
      <section className="card wide-card" aria-label="Patterns now">
        <div className="card-title">
          <h2>On your watchlist now</h2>
        </div>
        <p className="notice">
          Information only, not part of "What to do now". In our test on 116 markets since 2000, confirmed patterns reached their
          textbook target in 43.5% of the cases. Random days with the same target and stop did so in 43.6%.
        </p>
        {error && <p className="error">{error}</p>}
        {!rows && !error && <p className="muted">Looking for patterns…</p>}
        {rows && (
          <div className="table-wrap">
            <table className="table patterns-now">
              <thead>
                <tr>
                  <th>Symbol</th>
                  {PERIODS.map(([id, label]) => (
                    <th key={id}>{label}</th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {rows.map((r) => (
                  <tr key={r.symbol} data-testid={`patterns-${r.symbol}`}>
                    <td>
                      <strong>{r.symbol}</strong>
                    </td>
                    {r.patterns ? (
                      PERIODS.map(([id]) => (
                        <td key={id}>
                          {r.saved_until[id] && (
                            <small className="saved" title={savedNote(r.saved_until[id], id === "1h")}>
                              Saved prices, not current
                            </small>
                          )}
                          {r.patterns![id]?.map((p) => (
                            <button
                              key={p.id + p.start}
                              className="link-plain pattern-hit"
                              title={patternText(p, id === "1h")}
                              onClick={() => onOpenChart(r.symbol, id)}
                            >
                              <span className={tone(lean(p))}>{arrow(lean(p))}</span> {p.name}
                              <small className="muted"> {PATTERN_STATUS[p.status].toLowerCase()}</small>
                            </button>
                          ))}
                          {!r.patterns![id]?.length && <span className="muted">–</span>}
                        </td>
                      ))
                    ) : (
                      <td colSpan={PERIODS.length} className="error">
                        {r.error}
                      </td>
                    )}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
        <p className="muted small">
          Click a pattern to see it on the chart. Hour uses hourly candles, the others daily ones. Month shows patterns that started
          in the last 30 days, Year the large ones of the last 12 months. ▲ bullish, ▼ bearish, ◆ either way. "Open" means that no
          close has decided it yet.
        </p>
      </section>

      <PatternBackground />

      <section className="card wide-card" aria-label="Pattern library">
        <div className="card-title">
          <h2>Library{library && ` · ${library.entries.length} patterns`}</h2>
        </div>
        <div className="tabs small pattern-groups" role="group" aria-label="Kind of pattern">
          {[["all", "All"], ...Object.entries(library?.groups ?? {}).map(([id, label]) => [id, label.split(":")[0]])].map(([id, label]) => (
            <button key={id} className={group === id ? "active" : ""} aria-pressed={group === id} onClick={() => setGroup(id)}>
              {label}
            </button>
          ))}
        </div>
        <p className="muted small">
          {group !== "all" && library && `${library.groups[group]}. `}
          The app recognizes every example below by itself. Colored line: the pattern. Dashed line: the price that decides. Blue circle:
          the close that decided it.
        </p>
        <div className="pattern-grid">
          {shown.map((e) => (
            <article key={e.id} className="pattern-card" data-testid={`pattern-${e.id}`}>
              <h3>
                {e.name} <span className={`pattern-bias ${tone(e.bias)}`}>{BIAS[e.bias]}</span>
              </h3>
              {e.also && <p className="muted small">Also called {e.also}</p>}
              <PatternChart example={e.example} label={`Example: ${e.name}`} />
              <p>{e.looks}</p>
              <p>
                <b>Confirmed:</b> {e.confirm}
              </p>
              <p>
                <b>{e.bias ? "Cancelled:" : "No result:"}</b> {e.cancel}
              </p>
              <Evidence entry={e} />
              <RealExamples entry={e} />
            </article>
          ))}
        </div>
      </section>
    </main>
  );
}
