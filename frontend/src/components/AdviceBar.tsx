import type { AnalysisRow, Holding } from "../api";
import { fullDay, price } from "../format";
import { advice, HOLDING_TIMES, inShort, PERIOD, play, type Holdings, type Round } from "../round";
import { VerdictBadge, verdictClass } from "./VerdictBox";

interface MoveProps {
  row?: AnalysisRow;
  loading: boolean;
  holdings: Holdings;
  holding: Holding;
}

/** The move for one holding time with its reason, or why there is none. */
export function MoveText({ row, loading, holdings, holding }: MoveProps) {
  const p = play(row, holdings, holding);
  const first = holding !== "daily" ? row?.longer?.first_move : null;
  return (
    <div className="move">
      {p ? (
        <>
          <b data-testid="move">{p.both ?? p.move}</b>
          <span className="advice-headline">{p.reason}</span>
        </>
      ) : row?.verdict && row.stale ? (
        <>
          <VerdictBadge action={advice(row, holding)!.action} /> <b>No move until the prices are current</b>
        </>
      ) : row?.verdict ? (
        <b>No move yet: {first ? `the first one comes on ${fullDay(first)}` : "not enough price history"}</b>
      ) : (
        <span className="muted">{loading ? "Loading…" : "No advice for this symbol yet"}</span>
      )}
    </div>
  );
}

/** Day, Month and Year for one asset. The one the user follows is marked. */
export function Moves({ symbol, row, holdings, followed, viewed, prices, onOpen }: {
  symbol: string;
  row?: AnalysisRow;
  holdings: Holdings;
  followed: Holding;
  viewed?: Holding;
  /** Shows the sell price instead of the name, for a list with column titles. */
  prices?: boolean;
  onOpen: (holding: Holding) => void;
}) {
  return HOLDING_TIMES.map((h) => {
    const { text, tone } = inShort(row, holdings, h);
    const sell = prices && !row?.stale ? row?.sell_prices?.[h] : null;
    const first = h !== "daily" && row?.longer?.first_move;
    const title = first ? `First move on ${fullDay(first)}` : h === followed ? "You follow this one" : undefined;
    return (
      <button
        key={h}
        className={`move-chip tone-${tone} ${h === followed ? "followed" : ""} ${h === viewed ? "viewed" : ""}`}
        title={title}
        aria-label={`${symbol}, ${PERIOD[h].name}: ${text === "–" ? "no move yet" : text}${h === followed ? ", you follow this one" : ""}${sell?.price ? `, sell below ${price(sell.price)}` : ""}`}
        aria-pressed={viewed && h === viewed}
        onClick={() => onOpen(h)}
      >
        {!prices && <small>{PERIOD[h].name}</small>}
        {text}
        {prices && <small className="num">{sell?.price ? `▼ ${price(sell.price)}` : "\u00a0"}</small>}
      </button>
    );
  });
}

interface Props extends Omit<MoveProps, "holding"> {
  symbol: string;
  /** Null until the user has chosen; the asset then follows the daily advice. */
  holding: Holding | null;
  rounds: Round[];
  onOpen: () => void;
  /** Opens the Game page, on this holding time if one is given. */
  onGame: (holding?: Holding) => void;
}

/** "What to do now" for the open symbol, below the menu on every page except the Game page, which shows it as a card. */
export default function AdviceBar({ symbol, row, loading, holdings, holding: chosen, rounds, onOpen, onGame }: Props) {
  const holding = chosen ?? "daily";
  const action = advice(row, holding)?.action;
  const owned = holdings?.some((h) => h.symbol === symbol);
  const total = rounds.reduce((n, r) => n + r.order.length, 0);
  const open = rounds.reduce((n, r) => n + r.open.length, 0);
  return (
    <section className={`advice-bar ${action ? verdictClass(action) : ""}`} data-testid="advice-bar" data-tour="round" aria-label="Advice">
      <div className="card-move">
        <small>
          {row?.stale ? "From saved prices, not current" : `What to do now${row?.estimated_days?.length ? ", estimated price" : ""}`} · {symbol}
          {chosen && ` · ${PERIOD[chosen].held}`}
          {row?.verdict && holdings && <span className="owned"> · {owned ? "you own it" : "you don't own it"}</span>}
        </small>
        <MoveText row={row} loading={loading} holdings={holdings} holding={holding} />
      </div>
      {row?.verdict && (
        <div className="moves" role="group" aria-label="Advice by holding time">
          <Moves symbol={symbol} row={row} holdings={holdings} followed={holding} onOpen={onGame} />
        </div>
      )}
      <div className="bar-buttons">
        {row?.verdict && <button onClick={onOpen}>Details</button>}
        <button className="primary" onClick={() => onGame()}>
          {total && !open ? "Game: done" : "Play"}
          {open > 0 && <span className="play-count"> · {open} open</span>}
        </button>
      </div>
    </section>
  );
}
