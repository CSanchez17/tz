import type { AnalysisRow, Trigger } from "../api";
import { price } from "../format";
import { lightsToBuy, play, type Holdings, type Round } from "../round";
import { VerdictBadge, verdictClass } from "./VerdictBox";

interface Props {
  symbol: string;
  row?: AnalysisRow;
  loading: boolean;
  holdings: Holdings;
  round: Round;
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

function RoundPart({ symbol, round, onChecked }: Pick<Props, "symbol" | "round" | "onChecked">) {
  const total = round.order.length;
  if (total === 0) return null;
  const done = total - round.open.length;
  const next = round.open.find((s) => s !== symbol);
  const todo = [round.sell && `${round.sell} to sell`, round.buy && `${round.buy} you can buy`].filter(Boolean).join(" · ");
  return (
    <div className="round" data-testid="round">
      <small>
        <span className="round-label">{round.open.length ? "Today's round: " : "Round done: "}</span>
        {done} of {total} checked
        {todo && <span className="round-todo"> · {todo}</span>}
      </small>
      {round.open.length ? (
        <button className="primary" onClick={onChecked}>
          Got it<span className="round-next">{next ? `, next: ${next}` : ", finish the round"}</span>
        </button>
      ) : (
        <span className="round-done" title="Next round after the next close">✓ Next round after the next close</span>
      )}
      <div className="round-bar" role="progressbar" aria-label="Today's round" aria-valuemin={0} aria-valuemax={total} aria-valuenow={done}>
        <i style={{ width: `${(done / total) * 100}%` }} />
      </div>
    </div>
  );
}

/** "What to do now" for the open symbol, first on every page: one card of today's round through the watchlist. */
export default function AdviceBar({ symbol, row, loading, holdings, round, onOpen, onPractice, onChecked }: Props) {
  const v = row?.verdict;
  const p = play(row, holdings);
  const owned = holdings?.some((h) => h.symbol === symbol);
  const all = row?.ready_count ?? 0;
  const level = (t: Trigger) => `${price(t.price)} (${t.change})`;
  return (
    <section className={`advice-bar ${v ? verdictClass(v.action) : ""}`} data-testid="advice-bar" data-tour="round" aria-label="Today's round">
      <div className="card-move">
        <small>
          {row?.stale ? "From saved prices, not current" : `What to do now${row?.estimated_days?.length ? ", estimated price" : ""}`} · {symbol}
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
              <VerdictBadge action={v.action} /> <b>No move until the prices are current</b>
            </>
          ) : v ? (
            <b>No move yet: not enough price history</b>
          ) : (
            <span className="muted">{loading ? "Loading…" : "No advice for this symbol yet"}</span>
          )}
        </div>
        {v && (
          <div className="card-links">
            <button onClick={onOpen}>Details</button>
            {p && <button className="practice" onClick={onPractice}>Try it with pretend money</button>}
          </div>
        )}
      </div>
      {p && v && (
        <div className="card-levels num">
          {!v.young && (
            <div className="lights">
              <span role="img" aria-label={`${row!.long_count} of ${all} rules say buy`}>
                {Array.from({ length: all }, (_, i) => (
                  <i key={i} className={i < row!.long_count! ? "on" : ""} />
                ))}
              </span>
              <small>{lightsToBuy(all)} lights = buy</small>
            </div>
          )}
          <Track close={row!.close!} off={v.next_sell} on={v.next_buy} />
          <div className="level-text" data-testid="levels">
            {v.next_sell && <span className="down">▼ {v.young ? "Worse" : "Light off"} below {level(v.next_sell)}</span>}
            {v.next_buy && <span className="up">▲ {v.young ? "Better" : "Next light"} above {level(v.next_buy)}</span>}
            {!v.next_sell && !v.next_buy && <span className="muted">The next close cannot change this</span>}
          </div>
        </div>
      )}
      <RoundPart symbol={symbol} round={round} onChecked={onChecked} />
    </section>
  );
}
