import type { SignalRecord } from "../api";
import StatusBadge from "./StatusBadge";

interface Props {
  signals: SignalRecord[];
  onSelect: (symbol: string) => void;
}

export default function SignalFeed({ signals, onSelect }: Props) {
  return (
    <div className="card">
      <h2>Signal feed</h2>
      {signals.length === 0 ? (
        <p className="muted">No signals yet.</p>
      ) : (
        <ul className="list" aria-label="Signal feed">
          {signals.map((s) => (
            <li key={s.id}>
              <button className="row" onClick={() => onSelect(s.symbol)}>
                <span className="symbol">{s.symbol}</span>
                <span className="muted">{new Date(s.bar_ts).toLocaleString()}</span>
                <StatusBadge status={s.status} />
                {s.outcome && <span className="muted">{s.outcome}</span>}
              </button>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
