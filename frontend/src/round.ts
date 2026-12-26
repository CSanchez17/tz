import type { Advice, AnalysisRow, Holding, PositionRow } from "./api";
import { day } from "./format";

/** One clear move per asset, from the advice for its holding time and whether the user owns it. */
export type Move = "Sell" | "Keep only half" | "You can buy" | "Keep it" | "Wait";

export interface Play {
  move: Move;
  /** Both cases in words, when the app must not or cannot tell which one applies. */
  both: string | null;
  reason: string;
}

/** Null while it is unknown, or when advice about the user's own holdings is switched off. */
export type Holdings = PositionRow[] | null;

/** Every asset plays in one round only. Without a choice that is the daily one. */
export const HOLDING_TIMES: Holding[] = ["daily", "monthly", "long"];
export type HoldingOf = Record<string, Holding | null>;

/** Names of the three holding times: in the list, as a round, and in a sentence. */
export const PERIOD: Record<Holding, { name: string; round: string; held: string }> = {
  daily: { name: "Day", round: "Daily round", held: "followed daily" },
  monthly: { name: "Month", round: "Monthly round", held: "held for months" },
  long: { name: "Year", round: "Yearly round", held: "held for years" },
};

type Action = Exclude<Advice, "N/A">;
const OWNED: Record<Action, Move> = {
  "BUY / HOLD": "Keep it", HOLD: "Keep it", WAIT: "Keep it", "KEEP HALF": "Keep only half", "STAY OUT": "Sell",
};
const NOT_OWNED: Record<Action, Move> = {
  "BUY / HOLD": "You can buy", HOLD: "Wait", WAIT: "Wait", "KEEP HALF": "Wait", "STAY OUT": "Wait",
};

const CHECKED_KEY = "traderz.round";
/** Last card the user checked per symbol: the day its advice is from, and the advice. */
export type Checked = Record<string, { bar: string; action: string }>;

/** Rules that must say buy before a new purchase fits the advice (three quarters of them). */
export const lightsToBuy = (ready: number) => Math.ceil(ready * 0.75);

/** The advice for a holding time and the day it was decided. */
export function advice(row: AnalysisRow | undefined, holding: Holding): { action: Advice; bar: string } | null {
  if (!row?.verdict) return null;
  if (holding === "daily") return { action: row.verdict.action, bar: row.bar_ts! };
  const rule = row.longer![holding];
  return { action: rule.action, bar: rule.as_of ?? "" };
}

function why(row: AnalysisRow, holding: Holding): string {
  if (holding !== "daily") return row.longer![holding].text;
  const { long_count: on = 0, ready_count: all = 0 } = row;
  if (row.verdict!.young) return `${row.verdict!.headline}.`;
  return on === 0 ? `None of the ${all} rules says buy.` : `${on} of ${all} rules say buy.`;
}

/** Null without current prices or enough history: then there is no move. */
export function play(row: AnalysisRow | undefined, holdings: Holdings, holding: Holding = "daily"): Play | null {
  const action = advice(row, holding)?.action;
  if (!row || !action || action === "N/A" || row.stale) return null;
  const reason = why(row, holding);
  const [owned, not] = [OWNED[action], NOT_OWNED[action]];
  if (!holdings) {
    return { move: not, both: `If you own it: ${owned.toLowerCase()}. If you don't: ${not === "Wait" ? "wait" : "you can buy"}.`, reason };
  }
  const own = holdings.filter((h) => h.symbol === row.symbol);
  if (own.length === 0) return { move: not, both: null, reason };
  // The exit plan follows daily prices, so it does not count for assets held for longer.
  const plans = holding === "daily" ? own.map((h) => h.plan?.action) : [];
  if (owned === "Keep it" && plans.includes("SELL")) {
    return { move: "Sell", both: null, reason: "The price closed below the stop of your exit plan." };
  }
  if (owned === "Keep it" && plans.includes("TAKE PROFIT")) {
    return { move: "Keep it", both: null, reason: "A target of your exit plan is reached: you can sell a part." };
  }
  return { move: owned, both: null, reason: action === "WAIT" ? `Don't buy more. ${reason}` : reason };
}

/** The prices that turn the move, for the lines on the chart. An owner has nothing to buy, so only the sell price counts. */
export function turns(row: AnalysisRow | undefined, holdings: Holdings, holding: Holding) {
  if (!play(row, holdings, holding)) return { buy: null, sell: null };
  const owned = holdings?.some((h) => h.symbol === row!.symbol);
  const sell = row!.sell_prices?.[holding];
  const buy = owned ? null : row!.buy_prices?.[holding];
  // `due`: the price is beyond the level already, only the day of the decision is missing. Such a level is no line to wait for.
  return {
    buy: buy ? { ...buy, due: row!.close! > buy.price } : null,
    sell: sell?.price != null ? { price: sell.price, from: sell.from, due: row!.close! < sell.price } : null,
  };
}

/** What to do now and at which prices that changes, in one line under the chart. `show` writes a price. */
export function sentence(row: AnalysisRow | undefined, holdings: Holdings, holding: Holding, show: (price: number) => string): string | null {
  const p = play(row, holdings, holding);
  if (!p) return null;
  const { buy, sell } = turns(row, holdings, holding);
  const at = (t: { price: number; from: string | null }) => `${t.from ? "about " : ""}${show(t.price)}${t.from ? `, not before ${day(t.from)}` : ""}`;
  const dueOn = (t: { from: string | null }, what: string) => `at today's price it would turn to ${what} on ${day(t.from!)}`;
  const part = holding === "long" ? "sell half" : "sell";
  const selling = sell && (sell.due ? dueOn(sell, part) : `${part} below ${at(sell)}`);
  if (p.move === "Sell" || p.move === "Keep only half") return `${p.move} now.`;
  if (p.move === "Keep it") return `Keep it.${selling ? ` ${selling[0].toUpperCase()}${selling.slice(1)}.` : ""}`;
  const owner = OWNED[advice(row, holding)!.action as Action];
  const keep = owner === "Keep it" ? `keep${selling ? `, ${selling}` : ""}` : owner.toLowerCase();
  return `${p.move}.${buy ? (buy.due ? ` A${dueOn(buy, "buy").slice(1)}.` : ` Buy above ${at(buy)}.`) : ""} If you own it: ${keep}.`;
}

const SHORT: Record<Move, string> = { Sell: "Sell", "Keep only half": "Half", "You can buy": "Can buy", "Keep it": "Keep", Wait: "Wait" };
const TONE: Record<Move, string> = { Sell: "sell", "Keep only half": "half", "You can buy": "buy", "Keep it": "keep", Wait: "wait" };

/** The move in one or two words with its colour, for the list of all assets. Both cases when the app must not tell which applies. */
export function inShort(row: AnalysisRow | undefined, holdings: Holdings, holding: Holding): { text: string; tone: string } {
  const p = play(row, holdings, holding);
  const action = advice(row, holding)?.action;
  if (!p || !action || action === "N/A") return { text: "–", tone: "none" };
  if (holdings) return { text: SHORT[p.move], tone: TONE[p.move] };
  return { text: `${SHORT[OWNED[action]]} / ${SHORT[NOT_OWNED[action]].toLowerCase()}`, tone: TONE[OWNED[action]] };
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
  holding: Holding;
  /** Symbols with a move: sales first, then changed advice, then the order of the watchlist. */
  order: string[];
  open: string[];
  sell: number;
  buy: number;
}

/** The three rounds. A card is checked until its next close (daily or month end), or until its advice changes. */
export function buildRounds(
  symbols: string[], rows: Record<string, AnalysisRow>, holdings: Holdings, checked: Checked, holdingOf: HoldingOf,
): Round[] {
  return HOLDING_TIMES.map((holding) => {
    const plays = new Map(symbols.filter((s) => (holdingOf[s] ?? "daily") === holding).flatMap((s) => {
      const p = play(rows[s], holdings, holding);
      return p ? [[s, p] as const] : [];
    }));
    const rank = (s: string) => {
      if (["Sell", "Keep only half"].includes(plays.get(s)!.move)) return 0;
      const before = checked[s];
      return before && before.action !== advice(rows[s], holding)!.action ? 1 : 2;
    };
    const order = [...plays.keys()].sort((a, b) => rank(a) - rank(b));
    const count = (m: Move) => (holdings ? order.filter((s) => plays.get(s)!.move === m).length : 0);
    return {
      holding,
      order,
      open: order.filter((s) => {
        const now = advice(rows[s], holding)!;
        return checked[s]?.bar !== now.bar || checked[s]?.action !== now.action;
      }),
      sell: count("Sell"),
      buy: count("You can buy"),
    };
  });
}

/** Open cards after `symbol`: the rest of its round, then the other rounds. */
export function openAfter(rounds: Round[], holding: Holding, symbol: string | null): string[] {
  const own = rounds.filter((r) => r.holding === holding);
  return [...own, ...rounds.filter((r) => r.holding !== holding)].flatMap((r) => r.open).filter((s) => s !== symbol);
}
