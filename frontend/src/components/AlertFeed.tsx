import type { Alert } from "../api";
import { day, price } from "../format";

interface Props {
  alerts: Alert[];
  onSelect: (symbol: string) => void;
}

export default function AlertFeed({ alerts, onSelect }: Props) {
  return (
    <div className="card scroll grow" data-tour="alerts">
      <div className="card-title">
        <h2>Strategy alerts</h2>
        <span className="chip">{alerts.length}</span>
      </div>
      {alerts.length === 0 ? (
        <p className="empty">No alerts yet. A BUY or SELL appears here when a daily strategy changes state.</p>
      ) : (
        <ul className="list" aria-label="Strategy alerts">
          {alerts.map((a) => (
            <li key={a.id}>
              <button className="row" onClick={() => onSelect(a.symbol)} title={a.guidance}>
                <span className="symbol">{a.symbol}</span>
                <span className={`badge action-${a.action.toLowerCase()}`}>{a.action}</span>
                <span className="sub num">
                  {day(a.bar_ts)} close · {price(a.price)} · {a.strategy}
                </span>
              </button>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
