import { useEffect, useState } from "react";
import type { AnalysisRow, Holding, Trigger } from "../api";
import { day, fullDay, price } from "../format";
import { advice, HOLDING_TIMES, inShort, lightsToBuy, openAfter, play, type Holdings, type Round } from "../round";
import { VerdictBadge, verdictClass } from "./VerdictBox";

interface Props {
  symbol: string;
  row?: AnalysisRow;
  loading: boolean;
  holdings: Holdings;
  /** Null until the user has chosen; the asset is then in the daily round. */
  holding: Holding | null;
  rounds: Round[];
  onHolding: (holding: Holding) => void;
  onSelect: (symbol: string) => void;
  onOpen: () => void;
  onPractice: () => void;
  /** Marks the open card as checked and opens the next one. */
  onChecked: () => void;
}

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

const ROUND: Record<Holding, { tab: string; title: string; choice: string; held: string }> = {
  daily: { tab: "Daily", title: "Today's round", choice: "Days", held: "followed daily" },
  monthly: { tab: "Monthly", title: "Monthly round", choice: "Months", held: "held for months" },
  long: { tab: "Long term", title: "Long-term round", choice: "Years", held: "held for years" },
};

/** The rounds with assets in them; a click opens the next card of that round. */
function RoundTabs({ rounds, active, onSelect }: { rounds: Round[]; active: Holding; onSelect: (symbol: string) => void }) {
  const used = rounds.filter((r) => r.order.length > 0);
  if (!used.some((r) => r.holding !== "daily")) return null;
  return (
    <div className="round-tabs" role="group" aria-label="Rounds">
      {used.map((r) => (
        <button
          key={r.holding}
          className={r.holding === active ? "active" : ""}
          aria-pressed={r.holding === active}
          onClick={() => onSelect(r.open[0] ?? r.order[0])}
        >
          {ROUND[r.holding].tab} · {r.open.length ? `${r.order.length - r.open.length} of ${r.order.length}` : "✓ done"}
        </button>
      ))}
    </div>
  );
}

/** Asked once per asset. The answer decides its round and its rules. */
function HoldingChoice({ symbol, row, holding, onHolding }: Pick<Props, "symbol" | "row" | "holding" | "onHolding">) {
  const suggested = row?.longer?.suggested;
  if (!suggested) return null;
  return (
    <div className="holding-choice" role="group" aria-label={`How long do you want to hold ${symbol}?`} data-testid="holding-choice">
      <small>
        <span className="wide-label">How long do you want to hold {symbol}?</span>
        <span className="phone-label">Hold it for</span>
      </small>
      {HOLDING_TIMES.map((h) => (
        <button
          key={h}
          className={h === holding ? "active" : h === suggested ? "suggestion" : ""}
          title={h === suggested ? "Suggested for this asset" : undefined}
          onClick={() => onHolding(h)}
        >
          {ROUND[h].choice}
          {!holding && h === suggested && <span className="suggested"> (suggested)</span>}
        </button>
      ))}
    </div>
  );
}

function RoundPart({ symbol, round, rounds, nextCheck, onChecked }: Pick<Props, "symbol" | "rounds" | "onChecked"> & { round: Round; nextCheck?: string | null }) {
  const total = round.order.length;
  if (total === 0) return null;
  const done = total - round.open.length;
  const next = openAfter(rounds, round.holding, symbol)[0];
  const todo = [round.sell && `${round.sell} to sell`, round.buy && `${round.buy} you can buy`].filter(Boolean).join(" · ");
  const { title } = ROUND[round.holding];
  const again = `Next round after ${round.holding === "daily" || !nextCheck ? "the next close" : `the close of ${day(nextCheck)}`}`;
  return (
    <div className="round" data-testid="round">
      <small>
        <span className="round-label">{round.open.length ? `${title}: ` : "Round done: "}</span>
        {done} of {total} checked
        {todo && <span className="round-todo"> · {todo}</span>}
      </small>
      {round.open.length ? (
        <button className="primary" onClick={onChecked}>
          Got it<span className="round-next">{next ? `, next: ${next}` : ", finish the round"}</span>
        </button>
      ) : (
        <span className="round-done" title={again}>✓ {again}</span>
      )}
      <div className="round-bar" role="progressbar" aria-label={title} aria-valuemin={0} aria-valuemax={total} aria-valuenow={done}>
        <i style={{ width: `${(done / total) * 100}%` }} />
      </div>
    </div>
  );
}

function Lights({ on, label, hint }: { on: boolean[]; label: string; hint: string }) {
  return (
    <div className="lights">
      <span role="img" aria-label={label}>
        {on.map((x, i) => (
          <i key={i} className={x ? "on" : ""} />
        ))}
      </span>
      <small>{hint}</small>
    </div>
  );
}

/** The lights of the last month end. Prices in between change nothing. */
function MonthEnd({ row, holding }: { row: AnalysisRow; holding: "monthly" | "long" }) {
  const { lights, text } = row.longer![holding];
  const next = row.longer!.next_check;
  return (
    <div className="card-levels num">
      {lights.length > 0 && (
        <div title={lights.map((l) => `${l.on ? "✓" : "✗"} ${l.text}`).join("\n")}>
          <Lights on={lights.map((l) => l.on)} label={text} hint={holding === "monthly" ? "2 lights = buy, 0 = sell" : "1 light = keep, 0 = keep only half"} />
        </div>
      )}
      <div className="level-text" data-testid="levels">
        <span className="muted">Checked at month end{next && ` · next: ${day(next)}`}</span>
      </div>
    </div>
  );
}

/** "What to do now" for the open symbol, first on every page: one card of the rounds through the watchlist. */
export default function AdviceBar({ symbol, row, loading, holdings, holding: chosen, rounds, onHolding, onSelect, onOpen, onPractice, onChecked }: Props) {
  const [changing, setChanging] = useState(false);
  useEffect(() => setChanging(false), [symbol]);
  const v = row?.verdict;
  const holding = chosen ?? "daily";
  const p = play(row, holdings, holding);
  const round = rounds.find((r) => r.holding === holding)!;
  const action = advice(row, holding)?.action;
  const first = holding !== "daily" ? row?.longer?.first_move : null;
  const owned = holdings?.some((h) => h.symbol === symbol);
  const all = row?.ready_count ?? 0;
  const level = (t: Trigger) => `${price(t.price)} (${t.change})`;
  return (
    <section className={`advice-bar ${action ? verdictClass(action) : ""}`} data-testid="advice-bar" data-tour="round" aria-label="Today's round">
      <div className="card-top">
        <RoundTabs rounds={rounds} active={holding} onSelect={onSelect} />
        {(!chosen || changing) && (
          <HoldingChoice
            symbol={symbol}
            row={row}
            holding={chosen}
            onHolding={(h) => {
              setChanging(false);
              onHolding(h);
            }}
          />
        )}
      </div>
      <div className="card-move">
        <small>
          {row?.stale ? "From saved prices, not current" : `What to do now${row?.estimated_days?.length ? ", estimated price" : ""}`} · {symbol}
          {chosen && ` · ${ROUND[chosen].held}`}
          {p && holdings && <span className="owned"> · {owned ? "you own it" : "you don't own it"}</span>}
        </small>
        <div className="move">
          {p ? (
            <>
              <b data-testid="move">{p.both ?? p.move}</b>
              <span className="advice-headline">{p.reason}</span>
            </>
          ) : v && row?.stale ? (
            <>
              <VerdictBadge action={action!} /> <b>No move until the prices are current</b>
            </>
          ) : v ? (
            <b>No move yet: {first ? `the first one comes on ${fullDay(first)}` : "not enough price history"}</b>
          ) : (
            <span className="muted">{loading ? "Loading…" : "No advice for this symbol yet"}</span>
          )}
        </div>
        {v && (
          <div className="card-links">
            <button onClick={onOpen}>Details</button>
            {chosen && !changing && (
              <button onClick={() => setChanging(true)}>
                Change<span className="wide-label"> holding time</span>
              </button>
            )}
            {chosen && row && !row.stale && (
              <small className="others" data-testid="other-holding-times">
                {HOLDING_TIMES.filter((h) => h !== holding).map((h) => `${ROUND[h].tab}: ${inShort(row, holdings, h)}`).join(" · ")}
              </small>
            )}
            {p && <button className="practice" onClick={onPractice}>Try it with pretend money</button>}
          </div>
        )}
      </div>
      {p && holding !== "daily" && <MonthEnd row={row!} holding={holding} />}
      {p && v && holding === "daily" && (
        <div className="card-levels num">
          {!v.young && (
            <Lights
              on={Array.from({ length: all }, (_, i) => i < row!.long_count!)}
              label={`${row!.long_count} of ${all} rules say buy`}
              hint={`${lightsToBuy(all)} lights = buy`}
            />
          )}
          <Track close={row!.close!} off={v.next_sell} on={v.next_buy} />
          <div className="level-text" data-testid="levels">
            {v.next_sell && <span className="down">▼ {v.young ? "Worse" : "Light off"} below {level(v.next_sell)}</span>}
            {v.next_buy && <span className="up">▲ {v.young ? "Better" : "Next light"} above {level(v.next_buy)}</span>}
            {!v.next_sell && !v.next_buy && <span className="muted">The next close cannot change this</span>}
          </div>
        </div>
      )}
      <RoundPart symbol={symbol} round={round} rounds={rounds} nextCheck={row?.longer?.next_check} onChecked={onChecked} />
    </section>
  );
}
