import { useEffect, useState } from "react";
import { api, type Metrics, type Performance as Perf } from "../api";

const pct = (x: number | null) => (x === null ? "–" : `${(x * 100).toFixed(1)}%`);
const num = (x: number | null) => (x === null ? "–" : String(x));

function MetricsTable({ title, m }: { title: string; m: Metrics }) {
  return (
    <div className="card">
      <h2>{title}</h2>
      <dl className="metrics">
        <dt>Closed trades</dt>
        <dd>{m.trades}</dd>
        <dt>Win rate</dt>
        <dd>{pct(m.win_rate)}</dd>
        <dt>Profit factor</dt>
        <dd>{num(m.profit_factor)}</dd>
        <dt>Expectancy (R)</dt>
        <dd>{num(m.expectancy_r)}</dd>
        <dt>Total (R)</dt>
        <dd>{m.total_r}</dd>
        <dt>Max drawdown (R)</dt>
        <dd>{m.max_drawdown_r}</dd>
      </dl>
    </div>
  );
}

export default function Performance() {
  const [p, setP] = useState<Perf | null>(null);
  useEffect(() => {
    api.performance().then(setP).catch(() => undefined);
  }, []);
  if (!p) return <p className="muted">Loading…</p>;
  return (
    <main className="performance" aria-label="Performance">
      <MetricsTable title="Signals" m={p.signals} />
      <MetricsTable title="Vetoed (hypothetical)" m={p.vetoed_hypothetical} />
      <div className="card">
        <h2>Pipeline</h2>
        <dl className="metrics">
          {Object.entries(p.status_counts).map(([k, v]) => (
            <div key={k} style={{ display: "contents" }}>
              <dt>{k}</dt>
              <dd>{v}</dd>
            </div>
          ))}
          <dt>Cloud spend (month)</dt>
          <dd>
            ${p.cloud_spend_month_usd} / ${p.cloud_budget_usd}
          </dd>
        </dl>
      </div>
    </main>
  );
}
