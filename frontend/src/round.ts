import type { AnalysisRow, PositionRow, Verdict } from "./api";

/** One clear move per asset, from the daily advice and whether the user owns it. */
export type Move = "Sell" | "You can buy" | "Keep it" | "Wait";

export interface Play {
  move: Move;
  /** Both cases in words, when the app must not or cannot tell which one applies. */
  both: string | null;
  reason: string;
}

/** Null while it is unknown, or when advice about the user's own holdings is switched off. */
export type Holdings = PositionRow[] | null;

type Action = Exclude<Verdict["action"], "N/A">;
const OWNED: Record<Action, Move> = { "BUY / HOLD": "Keep it", HOLD: "Keep it", WAIT: "Keep it", "STAY OUT": "Sell" };
const NOT_OWNED: Record<Action, Move> = { "BUY / HOLD": "You can buy", HOLD: "Wait", WAIT: "Wait", "STAY OUT": "Wait" };

const CHECKED_KEY = "traderz.round";
/** Last card the user checked per symbol: its trading day and the advice on it. */
export type Checked = Record<string, { bar: string; action: string }>;

/** Rules that must say buy before a new purchase fits the advice (three quarters of them). */
export const lightsToBuy = (ready: number) => Math.ceil(ready * 0.75);

function why(row: AnalysisRow, v: Verdict): string {
  const { long_count: on = 0, ready_count: all = 0 } = row;
  if (v.young) return `${v.headline}.`;
  return on === 0 ? `None of the ${all} rules says buy.` : `${on} of ${all} rules say buy.`;
}

/** Null without current prices or enough history: then there is no move. */
export function play(row: AnalysisRow | undefined, holdings: Holdings): Play | null {
  const v = row?.verdict;
  if (!row || !v || v.action === "N/A" || row.stale) return null;
  const reason = why(row, v);
  if (!holdings) {
    const [own, not] = [OWNED[v.action], NOT_OWNED[v.action]];
    return { move: not, both: `If you own it: ${own.toLowerCase()}. If you don't: ${not === "Wait" ? "wait" : "you can buy"}.`, reason };
  }
  const own = holdings.filter((h) => h.symbol === row.symbol);
  if (own.length === 0) return { move: NOT_OWNED[v.action], both: null, reason };
  const plans = own.map((h) => h.plan?.action);
  if (OWNED[v.action] === "Keep it" && plans.includes("SELL")) {
    return { move: "Sell", both: null, reason: "The price closed below the stop of your exit plan." };
  }
  if (OWNED[v.action] === "Keep it" && plans.includes("TAKE PROFIT")) {
    return { move: "Keep it", both: null, reason: "A target of your exit plan is reached: you can sell a part." };
  }
  return { move: OWNED[v.action], both: null, reason: v.action === "WAIT" ? `Don't buy more. ${reason}` : reason };
}

export function loadChecked(): Checked {
  try {
    return JSON.parse(localStorage.getItem(CHECKED_KEY) ?? "{}") ?? {};
  } catch {
    return {};
  }
}

export const saveChecked = (c: Checked) => localStorage.setItem(CHECKED_KEY, JSON.stringify(c));

export interface Round {
  /** Symbols with a move: sales first, then changed advice, then the order of the watchlist. */
  order: string[];
  open: string[];
  sell: number;
  buy: number;
}

/** A card is checked until the next daily close, or until its advice changes. */
export function buildRound(symbols: string[], rows: Record<string, AnalysisRow>, holdings: Holdings, checked: Checked): Round {
  const plays = new Map(symbols.flatMap((s) => {
    const p = play(rows[s], holdings);
    return p ? [[s, p] as const] : [];
  }));
  const rank = (s: string) => {
    if (plays.get(s)!.move === "Sell") return 0;
    const before = checked[s];
    return before && before.action !== rows[s].verdict!.action ? 1 : 2;
  };
  const order = [...plays.keys()].sort((a, b) => rank(a) - rank(b));
  const count = (m: Move) => (holdings ? order.filter((s) => plays.get(s)!.move === m).length : 0);
  return {
    order,
    open: order.filter((s) => checked[s]?.bar !== rows[s].bar_ts || checked[s]?.action !== rows[s].verdict!.action),
    sell: count("Sell"),
    buy: count("You can buy"),
  };
}
