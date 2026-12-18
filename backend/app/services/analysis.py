"""Strategy overview for the whole watchlist (the Analysis tab). Daily bars change once a day, so results are
cached for a few minutes and symbols are fetched in parallel."""

import logging
import time
from concurrent.futures import ThreadPoolExecutor

from app.config import AssetClass, symbol_info
from app.core.strategies import current_states, events, verdict
from app.services.market_provider import get_bars

log = logging.getLogger(__name__)
TTL_SECONDS = 600
DAILY_BARS = 1500
_cache: dict[str, tuple[float, dict]] = {}


def strategy_states(symbol: str, asset_class: AssetClass) -> dict:
    daily = get_bars(symbol, asset_class, "1d", DAILY_BARS)
    states = current_states(daily)
    close = float(daily["close"].iloc[-1])
    return {
        "bar_ts": daily.index[-1].isoformat(),
        "close": close,
        "verdict": verdict(states, close),
        "spark": [round(float(x), 6) for x in daily["close"].tail(120)],  # ~6 months of daily closes
        "history_bars": len(daily),
        "long_count": sum(s["in_position"] for s in states),
        "ready_count": sum(s["ready"] for s in states),
        "strategies": states,
        "events": events(daily),
    }


def _row(symbol: str, asset_class: AssetClass) -> dict:
    info = symbol_info(symbol, asset_class)
    base = {"symbol": symbol, "asset_class": asset_class, **{k: info[k] for k in ("name", "exchange", "currency")}}
    try:
        st = strategy_states(symbol, asset_class)
    except Exception as e:  # one failing data source must not hide the other symbols
        log.warning("analysis failed for %s", symbol, exc_info=True)
        return base | {"error": str(e) or type(e).__name__}
    keep = ("id", "name", "action", "in_position", "guidance", "ready")
    st.pop("events", None)  # chart-only, keeps the overview small
    return base | {**st, "strategies": [{k: s[k] for k in keep} for s in st["strategies"]], "error": None}


def overview(watchlist: dict[str, AssetClass]) -> list[dict]:
    now = time.monotonic()
    stale = [s for s in watchlist if s not in _cache or now - _cache[s][0] > TTL_SECONDS]
    if stale:
        with ThreadPoolExecutor(max_workers=min(8, len(stale))) as pool:
            for symbol, row in zip(stale, pool.map(lambda s: _row(s, watchlist[s]), stale)):
                # failures are retried after a minute instead of the full TTL
                _cache[symbol] = (now if row["error"] is None else now - TTL_SECONDS + 60, row)
    return [_cache[s][1] for s in watchlist]
