import type { SignalRecord } from "../api";
import { time } from "../format";
import StatusBadge, { ExperimentalBadge } from "./StatusBadge";

interface Props {
  signals: SignalRecord[];
  onSelect: (symbol: string) => void;
}

export default function SignalFeed({ signals, onSelect }: Props) {
  return (
    <div className="card scroll grow" data-tour="signals">
      <div className="card-title">
        <h2>Signal feed</h2>
        <ExperimentalBadge />
      </div>
      {signals.length === 0 ? (
        <p className="empty">No signals yet. Setups appear here as soon as a scan finds one.</p>
      ) : (
        <ul className="list" aria-label="Signal feed">
          {signals.map((s) => (
            <li key={s.id}>
              <button className="row" onClick={() => onSelect(s.symbol)}>
                <span className="symbol">{s.symbol}</span>
                <StatusBadge status={s.status} />
                <span className="sub">
                  {time(s.bar_ts)}
                  {s.outcome && ` · ${s.outcome}${s.outcome_r != null ? ` (${s.outcome_r.toFixed(2)}R)` : ""}`}
                </span>
              </button>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
