import type { Pattern } from "../api";
import { day, price, time } from "../format";

export const PATTERN_COLOR = { "1": "#4ade80", "0": "#fbbf24", "-1": "#f87171" } as const;

/** Where the pattern points: the close that decided it, otherwise what the pattern usually means. */
export const lean = (p: Pattern): 1 | 0 | -1 => p.direction || p.bias;

export const PATTERN_STATUS: Record<Pattern["status"], string> = {
  forming: "Open",
  confirmed: "Confirmed",
  failed: "Failed",
  expired: "Expired",
};

const RESULT: Record<string, string> = {
  target: "reached",
  stopped: "not reached, the price broke the other line first",
  none: "not reached in time",
  open: "not reached yet",
};

/** What decides the pattern, or what decided it, with the exact closes. `fx` converts to the currency on screen. */
export function patternText(p: Pattern, hourly = false, fx = 1): string {
  const at = (n: number) => price(n * fx);
  const candle = hourly ? "an hourly close" : "a close";
  if (p.status === "forming") {
    if (p.bias === 0) return `Open. ${candle[0].toUpperCase()}${candle.slice(1)} above ${at(p.up)} or below ${at(p.down)} gives the direction.`;
    const [yes, no] = p.bias > 0 ? [`above ${at(p.up)}`, `below ${at(p.down)}`] : [`below ${at(p.down)}`, `above ${at(p.up)}`];
    return `Open. Confirmed by ${candle} ${yes}, cancelled by ${candle} ${no}.${p.target ? ` Textbook target ${at(p.target)}.` : ""}`;
  }
  const when = p.decided ? (hourly ? time(p.decided) : day(p.decided)) : "";
  const side = p.direction > 0 ? `above ${at(p.up)}` : `below ${at(p.down)}`;
  if (p.status === "failed") return `Failed on ${when}: closed ${side}.`;
  if (p.status === "expired") return "Expired: no close beyond the lines in time.";
  return `Confirmed on ${when}: closed ${side}.${p.target ? ` Textbook target ${at(p.target)}: ${RESULT[p.result ?? "open"]}.` : ""}`;
}

export const savedNote = (until: string, hourly = false): string =>
  `Saved prices until ${hourly ? time(until) : day(until)}: newer candles are missing, so this can be wrong. Updates by itself.`;

/** The short form for the legend: the closes that decide an open pattern, otherwise what became of it. */
export const patternLevels = (p: Pattern, fx = 1): string =>
  p.status === "forming" ? `▲ ${price(p.up * fx)} ▼ ${price(p.down * fx)}` : PATTERN_STATUS[p.status].toLowerCase();
