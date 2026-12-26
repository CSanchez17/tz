import { useEffect, useRef, useState, type ReactNode } from "react";
import type { AnalysisRow, Holding, PatternPeriod, Trigger, WatchlistItem } from "../api";
import { day, price } from "../format";
import { advice, HOLDING_TIMES, lightsToBuy, openAfter, PERIOD, play, type HoldingOf, type Holdings, type Move, type Round } from "../round";
import { usePractice } from "../practice";
import { Moves, MoveText } from "./AdviceBar";
import { CreditsBar, TradeBox, Trades } from "./Credits";
import { verdictClass } from "./VerdictBox";

interface Props {
  items: WatchlistItem[];
  rows: Record<string, AnalysisRow>;
  holdings: Holdings;
  holdingOf: HoldingOf;
  rounds: Round[];
  selected: string;
  /** Holding time to open with, from a click on another page. */
  start?: Holding;
  chart: (view: PatternPeriod, holding: Holding) => ReactNode;
  onSelect: (symbol: string) => void;
  onHolding: (holding: Holding) => void;
  onDetails: () => void;
  /** Marks the open card as checked and opens the next one. */
  onChecked: () => void;
}

// The whole history ("All") is only downloaded when the user opens it in the chart.
const CHART_VIEW: Record<Holding, PatternPeriod> = { daily: "1d", monthly: "1Y", long: "1Y" };
const DAILY_LIGHTS: Record<string, string> = {
  trend_sma200: "above the 200-day average",
  tsmom_12m: "12-month trend",
  donchian_55_20: "breakout",
  rsi2_meanrev: "pullback",
};

const FULL_SCALE_PCT = 10; // a level this far away or further stands at the end of the track

/** The last close in the middle, the closes that switch a light on or off beside it. */
function Track({ close, off, on }: { close: number; off: Trigger | null; on: Trigger | null }) {
  const at = (t: Trigger) => 50 + Math.max(-1, Math.min(1, ((t.price / close - 1) * 100) / FULL_SCALE_PCT)) * 48;
  return (
    <div className="level-track" aria-hidden="true">
      {off && <i className="off" style={{ width: `${at(off)}%` }} />}
      {on && <i className="on" style={{ left: `${at(on)}%` }} />}
      <b />
    </div>
  );
}

/** One light per rule, on when it says buy. They light up one after the other. */
function Lights({ row, holding }: { row: AnalysisRow; holding: Holding }) {
  const lights =
    holding === "daily"
      ? row.verdict!.young ? [] : (row.strategies ?? []).filter((s) => s.ready).map((s) => ({ on: s.in_position, text: DAILY_LIGHTS[s.id] }))
      : row.longer![holding].lights;
  if (lights.length === 0) return null;
  const need = {
    daily: `${lightsToBuy(lights.length)} lights = buy, 0 = sell`,
    monthly: "2 lights = buy, 0 = sell",
    long: "1 light = keep, 0 = keep only half",
  }[holding];
  return (
    <div className="game-lights">
      <ul aria-label={`${lights.filter((l) => l.on).length} of ${lights.length} lights on`}>
        {lights.map((l, i) => (
          <li key={l.text} className={l.on ? "on" : ""} style={{ animationDelay: `${i * 90}ms` }}>
            <i aria-hidden="true" />
            {l.text}
            <span className="sr-only">: {l.on ? "on" : "off"}</span>
          </li>
        ))}
      </ul>
      <small className="muted">{need}</small>
    </div>
  );
}

/** What can change the move, and when. */
function NextChange({ row, holding }: { row: AnalysisRow; holding: Holding }) {
  if (holding !== "daily") {
    const next = row.longer!.next_check;
    return <p className="level-text muted" data-testid="levels">Checked at month end{next && ` · next: ${day(next)}`}. Prices in between change nothing.</p>;
  }
  const { next_sell: off, next_buy: on, young } = row.verdict!;
  const level = (t: Trigger) => `${price(t.price)} (${t.change})`;
  return (
    <div className="num">
      <Track close={row.close!} off={off} on={on} />
      <div className="level-text" data-testid="levels">
        {off && <span className="down">▼ {young ? "Worse" : "Light off"} below {level(off)}</span>}
        {on && <span className="up">▲ {young ? "Better" : "Next light"} above {level(on)}</span>}
        {!off && !on && <span className="muted">The next close cannot change this</span>}
      </div>
    </div>
  );
}

/** At which price this move turns to sell, or why there is no such price. Owned assets also show their exit plan. */
function SellAt({ row, holding, holdings }: { row: AnalysisRow; holding: Holding; holdings: Holdings }) {
  const sell = row.sell_prices?.[holding];
  if (!sell) return null;
  const plans = holding === "daily" ? (holdings ?? []).filter((h) => h.symbol === row.symbol && h.plan?.stop) : [];
  const currency = row.currency === "USD" ? "" : ` ${row.currency}`;
  return (
    <div className="sell-at num" data-testid="sell-at">
      <span>
        <small>{holding === "long" ? "Sell half below" : "Sell below"}</small>
        {sell.price !== null ? (
          <>
            <b>{sell.from ? "about " : ""}{price(sell.price)}{currency}</b> ({sell.change_pct! >= 0 ? "+" : ""}{sell.change_pct!.toFixed(1)}%)
            {sell.from && ` · not before ${day(sell.from)}`}
          </>
        ) : (
          <b>{sell.now ? "Now" : "No price"}</b>
        )}
      </span>
      <small className="muted">{sell.text}{(sell.change_pct ?? 0) > 0 && " The price is below it now."}{sell.price !== null && " A level of the rules, not a forecast."}</small>
      {plans.map((h) => (
        <small key={h.id} data-testid="exit-plan">
          <b>Your exit plan:</b> stop {price(h.plan!.stop)} · target 1 {price(h.plan!.target_1)} · target 2 {price(h.plan!.target_2)}
        </small>
      ))}
    </div>
  );
}

/** Progress of the rounds in use; a click opens the next card of that round. */
function RoundTabs({ rounds, active, onSelect }: { rounds: Round[]; active: Holding; onSelect: (symbol: string) => void }) {
  return (
    <div className="round-tabs" role="group" aria-label="Rounds">
      {rounds.filter((r) => r.order.length > 0).map((r) => {
        const done = r.order.length - r.open.length;
        return (
          <button key={r.holding} className={r.holding === active ? "active" : ""} aria-pressed={r.holding === active} onClick={() => onSelect(r.open[0] ?? r.order[0])}>
            {PERIOD[r.holding].round} · {r.open.length ? `${done} of ${r.order.length}` : "✓ done"}
            <i className="round-bar"><i style={{ width: `${(done / r.order.length) * 100}%` }} /></i>
          </button>
        );
      })}
    </div>
  );
}

const RESULT: [Move, string][] = [
  ["Sell", "Sell"], ["Keep only half", "Keep only half"], ["You can buy", "You can buy"], ["Keep it", "Keep"], ["Wait", "Wait"],
];

/** Shown when every card is checked: what there is to do. */
function Result({ rounds, rows, holdings, onSelect }: Pick<Props, "rounds" | "rows" | "holdings" | "onSelect">) {
  const all = rounds.flatMap((r) => r.order.map((s) => ({ symbol: s, move: play(rows[s], holdings, r.holding)!.move })));
  const next = rounds.filter((r) => r.holding !== "daily").flatMap((r) => r.order).map((s) => rows[s].longer?.next_check).filter(Boolean).sort()[0];
  return (
    <div className="card game-result" role="status" aria-label="Result">
      <h2>All {all.length} checked. {holdings ? "This is what to do:" : "This is the result if you own none of them:"}</h2>
      <dl>
        {RESULT.map(([move, label]) => {
          const symbols = all.filter((x) => x.move === move).map((x) => x.symbol);
          return (
            symbols.length > 0 && (
              <div key={move}>
                <dt>{label}</dt>
                <dd>{symbols.map((s) => <button key={s} className="link" onClick={() => onSelect(s)}>{s}</button>)}</dd>
              </div>
            )
          );
        })}
      </dl>
      <p className="muted small">New daily cards come after the next close{next && `, the monthly ones after the close of ${day(next)}`}.</p>
    </div>
  );
}

/** The game: every asset with its Day, Month and Year move, one card at a time, and the chart that goes with it. */
export default function Game({ items, rows, holdings, holdingOf, rounds, selected, start, chart, onSelect, onHolding, onDetails, onChecked }: Props) {
  const row = rows[selected];
  const item = items.find((w) => w.symbol === selected);
  const chosen = holdingOf[selected] ?? null;
  const followed = chosen ?? "daily";
  // Each card opens on the holding time the user follows; the other two are one click away.
  const [look, setLook] = useState<{ symbol: string; holding: Holding } | null>(start ? { symbol: selected, holding: start } : null);
  const viewed = look?.symbol === selected ? look.holding : followed;
  const loading = Object.keys(rows).length === 0;
  const p = play(row, holdings, viewed);
  const action = advice(row, viewed)?.action;
  const suggested = row?.longer?.suggested;
  const open = new Set(rounds.flatMap((r) => r.open));
  const total = rounds.reduce((n, r) => n + r.order.length, 0);
  const next = openAfter(rounds, followed, selected)[0];
  const owned = holdings?.some((h) => h.symbol === selected);

  const account = usePractice();
  const [tab, setTab] = useState<"assets" | "trades">("assets");

  const card = useRef<HTMLElement>(null);
  const show = (symbol: string, holding: Holding | null = null) => {
    setLook(holding && { symbol, holding });
    onSelect(symbol);
    if (window.matchMedia("(max-width: 820px)").matches) card.current?.scrollIntoView({ behavior: "smooth", block: "start" });
  };
  const check = () => {
    setLook(null);
    onChecked();
  };

  const keys = useRef<(key: string) => boolean>(() => false);
  keys.current = (key) => {
    const at = items.findIndex((w) => w.symbol === selected);
    const step = { ArrowDown: 1, ArrowUp: -1 }[key];
    const holding = ({ d: "daily", m: "monthly", y: "long" } as Record<string, Holding>)[key];
    if (step) show(items[(at + step + items.length) % items.length].symbol);
    else if (holding) setLook({ symbol: selected, holding });
    else if (key === "ArrowRight" && open.size > 0) check();
    else return false;
    return true;
  };
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      const typing = (e.target as HTMLElement).closest?.("input, select, textarea, [role=dialog]");
      if (typing || e.ctrlKey || e.metaKey || e.altKey || document.querySelector(".tour, .chart-card.full")) return;
      if (keys.current(e.key.length === 1 ? e.key.toLowerCase() : e.key)) e.preventDefault();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);
  // The list follows the open card, without moving the page itself.
  const list = useRef<HTMLUListElement>(null);
  useEffect(() => {
    const box = list.current;
    const line = box?.querySelector<HTMLElement>(".selected");
    if (!box || !line || box.scrollHeight <= box.clientHeight) return;
    if (line.offsetTop < box.scrollTop || line.offsetTop + line.offsetHeight > box.scrollTop + box.clientHeight) {
      box.scrollTo({ top: line.offsetTop - box.clientHeight / 2, behavior: "smooth" });
    }
  }, [selected]);

  return (
    <main className="game" aria-label="Game">
      <section className="card game-list" aria-label="All assets">
        <CreditsBar account={account} />
        <div className="game-periods" role="group" aria-label="List">
          <button className={tab === "assets" ? "active" : ""} aria-pressed={tab === "assets"} onClick={() => setTab("assets")}>Assets</button>
          <button className={tab === "trades" ? "active" : ""} aria-pressed={tab === "trades"} onClick={() => setTab("trades")}>
            Trades{account.data && ` · ${account.data.trades.length}`}
          </button>
        </div>
        {tab === "trades" ? <Trades account={account} onSelect={(s) => show(s)} /> : <>
        <RoundTabs rounds={rounds} active={followed} onSelect={(s) => show(s)} />
        <div className="game-columns" aria-hidden="true">
          {HOLDING_TIMES.map((h) => <small key={h}>{PERIOD[h].name}</small>)}
        </div>
        <ul ref={list} aria-label="Day, Month and Year for every asset">
          {items.map((w) => (
            <li key={w.symbol} className={w.symbol === selected ? "selected" : ""} data-testid={`game-${w.symbol}`}>
              <button className="game-asset" onClick={() => show(w.symbol)} title={w.name}>
                <b>{w.symbol}</b>
                <small>{w.quote ? `${price(w.quote.last)} ` : ""}{w.quote && <span className={w.quote.change_pct >= 0 ? "up" : "down"}>{w.quote.change_pct >= 0 ? "+" : ""}{w.quote.change_pct.toFixed(2)}%</span>}</small>
              </button>
              <span className="game-check" title={open.has(w.symbol) ? "Not checked yet" : undefined}>
                {rounds.some((r) => r.order.includes(w.symbol)) && !open.has(w.symbol) && <span role="img" aria-label="Checked">✓</span>}
              </span>
              <Moves
                symbol={w.symbol}
                row={rows[w.symbol]}
                holdings={holdings}
                followed={holdingOf[w.symbol] ?? "daily"}
                prices
                viewed={w.symbol === selected ? viewed : undefined}
                onOpen={(h) => show(w.symbol, h)}
              />
            </li>
          ))}
        </ul>
        <p className="muted small game-legend">Outlined: the move you follow. ▼: the price where it turns to sell. A dash: no move yet.</p>
        </>}
      </section>

      <div className="game-main">
        {total > 0 && open.size === 0 && <Result rounds={rounds} rows={rows} holdings={holdings} onSelect={(s) => show(s)} />}
        <section ref={card} className={`card game-card ${action ? verdictClass(action) : ""}`} data-testid="game-card" aria-label={`Card: ${selected}`}>
          <div className="game-in" key={`${selected}-${viewed}`}>
            <div className="game-head">
              <h2>{selected}</h2>
              <small className="muted">
                {item && item.name !== selected && `${item.name} · `}
                {row?.stale ? "from saved prices, not current" : p && holdings && (owned ? "in your Portfolio" : "not in your Portfolio")}
                {row?.estimated_days?.length ? " · estimated price" : ""}
              </small>
            </div>
            <MoveText row={row} loading={loading} holdings={holdings} holding={viewed} />
            {p && <Lights row={row!} holding={viewed} />}
            {p && <SellAt row={row!} holding={viewed} holdings={holdings} />}
            {p && <NextChange row={row!} holding={viewed} />}
          </div>
          <div className="game-actions">
            <div className="game-periods" role="group" aria-label="Holding time">
              {HOLDING_TIMES.map((h) => (
                <button key={h} className={h === viewed ? "active" : ""} aria-pressed={h === viewed} onClick={() => setLook({ symbol: selected, holding: h })}>
                  {PERIOD[h].name}
                </button>
              ))}
            </div>
            {suggested && (
              <div className="game-follow" data-testid="follow">
                {chosen === viewed ? (
                  <span className="muted">✓ You follow {PERIOD[viewed].name}</span>
                ) : (
                  <button onClick={() => onHolding(viewed)}>Follow {PERIOD[viewed].name}</button>
                )}
                {!chosen && viewed !== suggested && <small className="muted">Suggested: {PERIOD[suggested].name}</small>}
                {!chosen && viewed === suggested && <small className="muted">Suggested for this asset</small>}
              </div>
            )}
            {item && <TradeBox symbol={selected} row={row} followed={followed} account={account} />}
            {open.size > 0 && (
              <button className="primary got-it" onClick={check}>
                {open.has(selected) ? `Got it, ${next ? `next: ${next}` : "finish"}` : `Next: ${next}`}
              </button>
            )}
            <div className="card-links">
              <button onClick={onDetails}>Details</button>
            </div>
            <small className="muted game-keys">Keys: → next card · ↑ ↓ asset · D M Y</small>
          </div>
        </section>
        {chart(CHART_VIEW[viewed], viewed)}
      </div>
    </main>
  );
}
