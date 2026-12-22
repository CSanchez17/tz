"""Last price and day change per watchlist symbol, cached briefly so polling the watchlist stays cheap."""

import logging
import math
import time
from concurrent.futures import ThreadPoolExecutor

from app.config import AssetClass
from app.services.market_provider import get_bars, is_current

log = logging.getLogger(__name__)
TTL_SECONDS = 120
_cache: dict[str, tuple[float, dict | None]] = {}


def _quote(symbol: str, asset_class: AssetClass) -> dict | None:
    intraday = get_bars(symbol, asset_class, "1h", 30)
    daily = get_bars(symbol, asset_class, "1d", 10)
    if intraday.empty or daily.empty:
        return None
    last_ts = intraday.index[-1]
    last = float(intraday["close"].iloc[-1])
    # Reference = close of the last daily bar that ended before the day of the latest hourly bar.
    prior = daily["close"][daily.index < last_ts.normalize()]
    if prior.empty:
        return None
    prev_close = float(prior.iloc[-1])
    change = (last / prev_close - 1) * 100 if prev_close else math.nan
    return {"last": last, "prev_close": prev_close, "change_pct": round(change, 2), "as_of": last_ts.isoformat(),
            "stale": not is_current(symbol, "1h")}


def quotes(watchlist: dict[str, AssetClass]) -> dict[str, dict | None]:
    now = time.monotonic()
    stale = [s for s in watchlist if s not in _cache or now - _cache[s][0] > TTL_SECONDS]

    def fetch(symbol: str) -> tuple[str, dict | None]:
        try:
            return symbol, _quote(symbol, watchlist[symbol])
        except Exception:
            log.warning("quote failed for %s", symbol, exc_info=True)
            return symbol, None

    if stale:
        with ThreadPoolExecutor(max_workers=min(8, len(stale))) as pool:
            for symbol, q in pool.map(fetch, stale):
                # saved prices are not kept, so new ones show as soon as the source answers again
                _cache[symbol] = (float("-inf") if q and q["stale"] else now, q)
    return {s: _cache[s][1] for s in watchlist}
