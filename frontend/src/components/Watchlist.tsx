import type { WatchlistItem } from "../api";
import StatusBadge from "./StatusBadge";

interface Props {
  items: WatchlistItem[];
  selected: string | null;
  onSelect: (symbol: string) => void;
}

export default function Watchlist({ items, selected, onSelect }: Props) {
  return (
    <div className="card">
      <h2>Watchlist</h2>
      <ul className="list" aria-label="Watchlist">
        {items.map((w) => (
          <li key={w.symbol}>
            <button
              className={`row ${w.symbol === selected ? "selected" : ""}`}
              onClick={() => onSelect(w.symbol)}
              data-testid={`watch-${w.symbol}`}
            >
              <span className="symbol">{w.symbol}</span>
              <span className="muted">{w.asset_class}</span>
              <StatusBadge status={w.last?.status ?? null} />
            </button>
          </li>
        ))}
      </ul>
    </div>
  );
}
