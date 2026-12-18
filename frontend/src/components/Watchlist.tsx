import type { WatchlistItem } from "../api";
import { price } from "../format";
import StatusBadge from "./StatusBadge";

interface Props {
  items: WatchlistItem[];
  selected: string | null;
  onSelect: (symbol: string) => void;
}

function subline(w: WatchlistItem): string {
  const last = w.last;
  if (!last) return "Not scanned yet";
  if (last.signal && (last.status === "LONG" || last.status === "SHORT")) {
    return `R:R ${last.risk?.reward_risk ?? "–"} · confidence ${last.signal.confidence}/10`;
  }
  return last.reasons[0] ?? "";
}

export default function Watchlist({ items, selected, onSelect }: Props) {
  return (
    <div className="card watchlist-card" data-tour="watchlist">
      <div className="card-title">
        <h2>Watchlist</h2>
        <span className="chip">{items.length}</span>
      </div>
      <p className="muted small hint">Click a symbol to open its chart and analysis.</p>
      <ul className="list" aria-label="Watchlist">
        {items.map((w) => (
          <li key={w.symbol}>
            <button
              className={`row ${w.symbol === selected ? "selected" : ""}`}
              onClick={() => onSelect(w.symbol)}
              data-testid={`watch-${w.symbol}`}
            >
              <span>
                <span className="symbol">{w.symbol}</span> <span className="chip">{w.asset_class}</span>
                {w.exchange !== "US" && w.exchange !== "Crypto" && <span className="chip">{w.exchange}</span>}
              </span>
              <StatusBadge status={w.last?.status ?? null} />
              {w.quote && (
                <span className="quote num" data-testid={`quote-${w.symbol}`}>
                  {price(w.quote.last)} {w.currency !== "USD" && <small className="muted">{w.currency} </small>}
                  <span className={w.quote.change_pct >= 0 ? "up" : "down"}>
                    {w.quote.change_pct >= 0 ? "+" : ""}
                    {w.quote.change_pct.toFixed(2)}%
                  </span>
                </span>
              )}
              <span className="sub" title={w.name}>
                {w.name !== w.symbol ? `${w.name} · ` : ""}
                {subline(w)}
              </span>
            </button>
          </li>
        ))}
      </ul>
    </div>
  );
}
