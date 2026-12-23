import { useEffect, useState } from "react";
import { api, type Metrics, type Performance as Perf } from "../api";
import ModelPortfolios from "./ModelPortfolios";
import PaperRecord from "./PaperRecord";
import Simulation from "./Simulation";
import StrategyBacktest from "./StrategyBacktest";

const pct = (x: number | null) => (x === null ? "–" : `${(x * 100).toFixed(1)}%`);
const num = (x: number | null) => (x === null ? "–" : String(x));

function MetricsCard({ title, hint, m }: { title: string; hint: string; m: Metrics }) {
  return (
    <div className="card">
      <div className="card-title">
        <h2>{title}</h2>
        <span className="chip">{m.trades} closed</span>
      </div>
      <div className="tiles num">
        <div className="tile">
          <small>Closed trades</small>
          <strong>{m.trades}</strong>
        </div>
        <div className="tile">
          <small>Win rate</small>
          <strong>{pct(m.win_rate)}</strong>
        </div>
        <div className="tile">
          <small>Profit factor</small>
          <strong>{num(m.profit_factor)}</strong>
        </div>
        <div className="tile">
          <small>Expectancy (R)</small>
          <strong>{num(m.expectancy_r)}</strong>
        </div>
        <div className="tile">
          <small>Total (R)</small>
          <strong>{m.total_r}</strong>
        </div>
        <div className="tile">
          <small>Max drawdown (R)</small>
          <strong>{m.max_drawdown_r}</strong>
        </div>
      </div>
      {m.trades === 0 && <p className="empty">{hint}</p>}
    </div>
  );
}

export default function Performance({ symbols }: { symbols: string[] }) {
  const [p, setP] = useState<Perf | null>(null);
  useEffect(() => {
    api.performance().then(setP).catch(() => undefined);
  }, []);
  if (!p) return <p className="empty" style={{ padding: 16 }}>Loading…</p>;
  return (
    <main className="performance" aria-label="Performance">
      <Simulation />
      <PaperRecord />
      <ModelPortfolios />
      <StrategyBacktest symbols={symbols} />
      <MetricsCard
        title="Signals"
        hint="No closed trades yet. Outcomes appear once a signal hits its stop, or TP1 and then the entry or TP2."
        m={p.signals}
      />
      <MetricsCard
        title="Vetoed (hypothetical)"
        hint="Vetoed setups are tracked as if taken, to prove the narrative veto helps."
        m={p.vetoed_hypothetical}
      />
      <div className="card">
        <div className="card-title">
          <h2>Pipeline</h2>
        </div>
        <dl className="kv num">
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
