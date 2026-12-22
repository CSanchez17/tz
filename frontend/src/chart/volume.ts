import type { Candle } from "../api";

export const VOLUME_COLORS = { buy: "#1f8a4c", sell: "#a8323a" };

/** Estimated buying part of a candle's volume. The price sources only send the total, so it is split by where the
 * candle closed in its range: at the high = all buying, at the low = all selling, no range = half and half. */
export function buyVolume({ high, low, close, volume }: Candle): number {
  return high > low ? (volume * (close - low)) / (high - low) : volume / 2;
}
