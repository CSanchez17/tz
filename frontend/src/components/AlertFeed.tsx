import type { Alert, SmartAlert } from "../api";
import { day, price, time } from "../format";

interface Props {
  alerts: Alert[];
  smart: SmartAlert[];
  onSelect: (symbol: string) => void;
}

export default function AlertFeed({ alerts, smart, onSelect }: Props) {
  const total = alerts.length + smart.length;
  return (
    <div className="card scroll grow" data-tour="alerts">
      <div className="card-title">
        <h2>Alerts</h2>
        <span className="chip">{total}</span>
      </div>
      {total === 0 && (
        <p className="empty">
          No alerts yet. Stops, targets, changes of "What to do", earnings of what you own, big market days and strategy
          BUY/SELL signals appear here.
        </p>
      )}
      {smart.length > 0 && (
        <ul className="list" aria-label="Position and market alerts">
          {smart.map((a) => (
            <li key={`s${a.id}`}>
              <button
                className={`row smart smart-${a.severity}`}
                onClick={() => a.symbol && onSelect(a.symbol)}
                title={a.body}
              >
                <span className="symbol">{a.title}</span>
                <span className={`badge kind-${a.kind.toLowerCase()}`}>{a.kind}</span>
                <span className="sub">
                  {time(a.created_at)} · {a.body}
                </span>
              </button>
            </li>
          ))}
        </ul>
      )}
      {alerts.length > 0 && (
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
