import { useState } from "react";
import { api, type SignalRecord } from "../api";
import { money, price, time } from "../format";
import PlaybookChecks from "./PlaybookChecks";
import StatusBadge, { ExperimentalBadge } from "./StatusBadge";

interface Props {
  symbol: string | null;
  record: SignalRecord | null;
  paperTrading: boolean;
  onOrdered: () => void;
}

function riskColor(score: number): string {
  if (score >= 7) return "var(--red)";
  if (score >= 5) return "var(--amber)";
  return "var(--green)";
}

export default function SignalPanel({ symbol, record, paperTrading, onOrdered }: Props) {
  const [orderMsg, setOrderMsg] = useState<string | null>(null);
  if (!record) {
    return (
      <div className="card scroll grow" data-tour="decision">
        <div className="card-title">
          <h2>Decision</h2>
        </div>
        <p className="empty">{symbol ?? "This symbol"} has not been scanned yet. Press "Scan now".</p>
        {symbol && <PlaybookChecks symbol={symbol} refreshKey={undefined} />}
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
    <div className="card scroll grow" data-testid="signal-panel" data-tour="decision">
      <div className="card-title">
        <h2>Decision</h2>
        <StatusBadge status={record.status} />
        {s && <ExperimentalBadge />}
      </div>
      <div className="muted">
        {record.symbol} · {record.timeframe} bar of {time(record.bar_ts)}
      </div>

      {record.reasons.length > 0 && (
        <ul className="reasons" aria-label="Reasons">
          {record.reasons.map((x) => (
            <li key={x}>{x}</li>
          ))}
        </ul>
      )}

      {s && r && (
        <>
          <p className="muted" data-testid="experimental-note">
            Experimental, not part of "What to do now". In a test on 88 stocks and funds (March 2024 to December 2026)
            these 1-hour setups lost 0.37 of the amount risked per trade on average, and 15% of the trades won. For
            Bitcoin and Ether (216 trades since 2018) the result was about zero.
          </p>
          <section aria-label="Trade ticket">
            <div className="levels num">
              <div className="level wide">
                <small>What</small>
                <strong>
                  {s.action} {s.symbol}
                </strong>
              </div>
              <div className="level wide">
                <small>Where</small>
                <strong>
                  Entry {price(s.entry_zone[0])} – {price(s.entry_zone[1])}
                </strong>
              </div>
              <div className="level stop">
                <small>Stop loss</small>
                <strong>{price(s.stop_loss)}</strong>
              </div>
              <div className="level tp">
                <small>Take profit 1</small>
                <strong>{price(s.take_profit_1)}</strong>
              </div>
              <div className="level tp wide">
                <small>Take profit 2</small>
                <strong>{price(s.take_profit_2)}</strong>
              </div>
            </div>
            <div className="kpis num">
              <div className="kpi">
                <small>R:R</small>
                <strong>{r.reward_risk}</strong>
              </div>
              <div className="kpi">
                <small>Confidence</small>
                <strong>{s.confidence}/10</strong>
              </div>
              <div className="kpi">
                <small>Size</small>
                <strong>{money(r.quantity)}</strong>
              </div>
            </div>
            <p className="muted num" data-testid="risk">
              {money(r.quantity)} units · ${money(r.dollar_risk)} at risk · R:R {r.reward_risk}
            </p>
            <div className="section">
              <h3>When</h3>
              <p className="when">{s.when_to_act}</p>
              <p className="muted">{s.theoretical_basis}</p>
            </div>
          </section>

          <section className="section" aria-label="Reasons to fail">
            <h3>3 reasons it could fail</h3>
            <ol>
              {s.three_reasons_to_fail.map((x) => (
                <li key={x}>{x}</li>
              ))}
            </ol>
          </section>
        </>
      )}

      <PlaybookChecks symbol={record.symbol} refreshKey={record.id} />

      {triage && (
        <section className="section" aria-label="News triage">
          <h3>News</h3>
          <p>
            Sentiment {triage.sentiment.toFixed(2)} {triage.hype && <span className="badge status-vetoed">HYPE</span>}
          </p>
          <p className="muted">{triage.summary}</p>
        </section>
      )}

      <section className="section" aria-label="Narrative audit">
        <h3>Narrative audit</h3>
        {audit ? (
          <>
            <p>
              Manipulation risk <strong>{audit.manipulation_risk}/10</strong>
            </p>
            <div className="meter">
              <div
                style={{ width: `${audit.manipulation_risk * 10}%`, background: riskColor(audit.manipulation_risk) }}
              />
            </div>
            <p className="num">
              Sentiment {audit.net_sentiment.toFixed(2)} · {audit.price_narrative_divergence} · {audit.integrity_verdict}
            </p>
            <p className="muted">{audit.forensic_summary}</p>
            {audit.red_flags.map((f, i) => (
              <details key={i}>
                <summary>
                  {f.severity}: {f.claim}
                </summary>
                <p>{f.contradicting_fact}</p>
                {f.source_url && (
                  <a href={f.source_url} target="_blank" rel="noreferrer">
                    Source
                  </a>
                )}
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
