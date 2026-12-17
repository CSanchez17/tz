import { useState } from "react";
import { api, type SignalRecord } from "../api";
import StatusBadge from "./StatusBadge";

interface Props {
  record: SignalRecord | null;
  paperTrading: boolean;
  onOrdered: () => void;
}

const fmt = (n: number) => n.toLocaleString(undefined, { maximumFractionDigits: 2 });

export default function SignalPanel({ record, paperTrading, onOrdered }: Props) {
  const [orderMsg, setOrderMsg] = useState<string | null>(null);
  if (!record) {
    return (
      <div className="card">
        <h2>Decision</h2>
        <p className="muted">Not scanned yet. Press "Scan now".</p>
      </div>
    );
  }
  const { signal: s, risk: r, audit, triage } = record;
  const actionable = record.status === "LONG" || record.status === "SHORT";

  const order = async () => {
    try {
      const res = await api.paperOrder(record.id);
      setOrderMsg(`Paper order submitted (${res.order_id})`);
      onOrdered();
    } catch (e) {
      setOrderMsg((e as Error).message);
    }
  };

  return (
    <div className="card" data-testid="signal-panel">
      <h2>
        Decision <StatusBadge status={record.status} />
      </h2>
      <p className="muted">Bar {new Date(record.bar_ts).toLocaleString()}</p>

      {record.reasons.length > 0 && (
        <ul className="reasons" aria-label="Reasons">
          {record.reasons.map((x) => (
            <li key={x}>{x}</li>
          ))}
        </ul>
      )}

      {s && r && (
        <>
          <section className="ticket" aria-label="Trade ticket">
            <dl>
              <dt>What</dt>
              <dd>
                {s.action} {s.symbol}
              </dd>
              <dt>When</dt>
              <dd>{s.when_to_act}</dd>
              <dt>Where</dt>
              <dd>
                Entry {fmt(s.entry_zone[0])} – {fmt(s.entry_zone[1])}
                <br />
                Stop {fmt(s.stop_loss)} · TP1 {fmt(s.take_profit_1)} · TP2 {fmt(s.take_profit_2)}
              </dd>
              <dt>Risk</dt>
              <dd data-testid="risk">
                {fmt(r.quantity)} units · ${fmt(r.dollar_risk)} at risk · R:R {r.reward_risk}
              </dd>
              <dt>Confidence</dt>
              <dd>{s.confidence}/10</dd>
            </dl>
            <p>{s.theoretical_basis}</p>
          </section>

          <section aria-label="Reasons to fail">
            <h3>3 reasons it could fail</h3>
            <ol>
              {s.three_reasons_to_fail.map((x) => (
                <li key={x}>{x}</li>
              ))}
            </ol>
          </section>
        </>
      )}

      {triage && (
        <section aria-label="News triage">
          <h3>News</h3>
          <p>
            Sentiment {triage.sentiment.toFixed(2)} {triage.hype && <span className="badge status-vetoed">HYPE</span>}
          </p>
          <p className="muted">{triage.summary}</p>
        </section>
      )}

      <section aria-label="Narrative audit">
        <h3>Narrative audit</h3>
        {audit ? (
          <>
            <p>
              Manipulation risk <strong>{audit.manipulation_risk}/10</strong> · sentiment {audit.net_sentiment.toFixed(2)} ·{" "}
              {audit.price_narrative_divergence} · {audit.integrity_verdict}
            </p>
            <p className="muted">{audit.forensic_summary}</p>
            {audit.red_flags.map((f, i) => (
              <details key={i}>
                <summary>
                  {f.severity}: {f.claim}
                </summary>
                <p>{f.contradicting_fact}</p>
                <a href={f.source_url} target="_blank" rel="noreferrer">
                  Source
                </a>
              </details>
            ))}
          </>
        ) : (
          <p className="muted">Not triggered for this bar.</p>
        )}
      </section>

      {actionable && (
        <div className="actions">
          <button
            onClick={order}
            disabled={!paperTrading || !!record.broker_order_id}
            title={paperTrading ? "" : "Set Alpaca keys to enable paper trading"}
          >
            {record.broker_order_id ? "Paper order sent" : "Send to Alpaca paper"}
          </button>
          {orderMsg && <p className="muted">{orderMsg}</p>}
        </div>
      )}
    </div>
  );
}
