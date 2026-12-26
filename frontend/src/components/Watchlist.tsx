import { useState, type FormEvent } from "react";
import { api, type Advice, type AnalysisRow, type PlanLimits, type WatchlistItem } from "../api";
import { price } from "../format";
import { advice as adviceFor } from "../round";
import { VERDICT_MEANING, VerdictBadge } from "./VerdictBox";

interface Props {
  items: WatchlistItem[];
  advice: Record<string, AnalysisRow>; // holds "What to do now" per symbol
  selected: string | null;
  onSelect: (symbol: string) => void;
  onAdded: (symbol: string) => void; // selects it, but the list stays in view
  onChanged: () => void;
  limits?: PlanLimits; // with sign-in: the plan's symbol limit
}

/** The hourly setup while there is one, then the name and the advice in plain words. */
function subline(w: WatchlistItem, advice?: Advice): string {
  const setup = w.last?.status === "LONG" || w.last?.status === "SHORT" ? `Experimental 1h ${w.last.status}` : null;
  const name = w.name !== w.symbol ? w.name : null;
  return [setup, name, w.holding === "monthly" ? "For months" : w.holding === "long" ? "For years" : null, advice && VERDICT_MEANING[advice]].filter(Boolean).join(" · ");
}

/** Crypto pairs ("BTC/USD") and indices ("^GSPC") are recognised from the ticker; stocks and ETFs need a choice. */
function needsClass(symbol: string): boolean {
  return !symbol.includes("/") && !symbol.startsWith("^");
}

function AddSymbol({ onAdded }: { onAdded: (symbol: string) => void }) {
  const [symbol, setSymbol] = useState("");
  const [assetClass, setAssetClass] = useState("STOCK");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const ticker = symbol.trim().toUpperCase();

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    if (!ticker) return;
    setBusy(true);
    setError(null);
    try {
      await api.addSymbol(ticker, needsClass(ticker) ? assetClass : undefined);
      setSymbol("");
      onAdded(ticker);
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setBusy(false);
    }
  };

  return (
    <form className="add-symbol" onSubmit={submit} aria-label="Add symbol">
      <input
        value={symbol}
        onChange={(e) => setSymbol(e.target.value)}
        placeholder="Ticker, e.g. TSLA, VWCE.DE, SOL/USD"
        aria-label="Ticker"
        maxLength={20}
        autoFocus
      />
      {needsClass(ticker) && (
        <select value={assetClass} onChange={(e) => setAssetClass(e.target.value)} aria-label="Asset class">
          <option value="STOCK">Stock</option>
          <option value="ETF">ETF</option>
        </select>
      )}
      <button className="primary" type="submit" disabled={busy || !ticker}>
        {busy ? "Checking…" : "Add"}
      </button>
      {error && (
        <p className="form-error" role="alert">
          {error}
        </p>
      )}
      <p className="muted small">
        The price data is checked before the symbol is added. Removing a symbol keeps its signal and alert history.
      </p>
    </form>
  );
}

export default function Watchlist({ items, advice, selected, onSelect, onAdded, onChanged, limits }: Props) {
  const [editing, setEditing] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const remove = async (symbol: string) => {
    setError(null);
    try {
      await api.removeSymbol(symbol);
      onChanged();
    } catch (err) {
      setError((err as Error).message);
    }
  };

  return (
    <div className="card watchlist-card" data-tour="watchlist">
      <div className="card-title">
        <h2>Watchlist</h2>
        <span className="title-actions">
          <span className="chip" title={limits ? `${limits.label} plan: up to ${limits.symbols} symbols` : undefined}>
            {limits ? `${items.length} / ${limits.symbols}` : items.length}
          </span>
          <button
            className="link"
            onClick={() => {
              setEditing((v) => !v);
              setError(null);
            }}
            aria-pressed={editing}
            data-testid="watchlist-edit"
          >
            {editing ? "Done" : "Edit"}
          </button>
        </span>
      </div>
      {editing && limits && (
        <p className="muted small" data-testid="plan-hint">
          {limits.label} plan: up to {limits.symbols} symbols{limits.crypto ? ", crypto included" : ", no crypto"}.
          {items.length >= limits.symbols && " The list is full: remove one or upgrade."}
        </p>
      )}
      {editing ? (
        <AddSymbol
          onAdded={(s) => {
            onChanged();
            onAdded(s);
          }}
        />
      ) : (
        <p className="muted small hint">Click a symbol to open its chart and analysis.</p>
      )}
      {error && (
        <p className="form-error" role="alert">
          {error}
        </p>
      )}
      <ul className="list" aria-label="Watchlist">
        {items.map((w) => {
          const action = adviceFor(advice[w.symbol], w.holding ?? "daily")?.action;
          return (
          <li key={w.symbol} className={editing ? "editing" : ""}>
            <button
              className={`row ${w.symbol === selected ? "selected" : ""}`}
              onClick={() => onSelect(w.symbol)}
              data-testid={`watch-${w.symbol}`}
            >
              <span>
                <span className="symbol">{w.symbol}</span> <span className="chip">{w.asset_class}</span>
                {w.exchange !== "US" && w.exchange !== "Crypto" && <span className="chip">{w.exchange}</span>}
              </span>
              {w.paused ? (
                <span className="badge paused" title="Over your plan's limit: kept on the list but not scanned">
                  paused
                </span>
              ) : (
                action && <VerdictBadge action={action} />
              )}
              {w.quote && (
                <span className="quote num" data-testid={`quote-${w.symbol}`}>
                  {price(w.quote.last)} {w.currency !== "USD" && <small className="muted">{w.currency} </small>}
                  <span className={w.quote.change_pct >= 0 ? "up" : "down"}>
                    {w.quote.change_pct >= 0 ? "+" : ""}
                    {w.quote.change_pct.toFixed(2)}%
                  </span>
                  {w.quote.stale && <span className="badge saved">saved</span>}
                </span>
              )}
              <span className="sub" title={w.name}>
                {subline(w, action)}
              </span>
            </button>
            {editing && (
              <button
                className="remove"
                onClick={() => remove(w.symbol)}
                disabled={items.length <= 1}
                aria-label={`Remove ${w.symbol}`}
                title={`Remove ${w.symbol} from the watchlist`}
              >
                ×
              </button>
            )}
          </li>
          );
        })}
      </ul>
    </div>
  );
}
