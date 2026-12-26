"""Strategy overview for the whole watchlist (the Analysis tab). Daily bars change once a day, so results are
cached for a few minutes and symbols are fetched in parallel."""

import logging
import threading
import time
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor

import pandas as pd

from app.config import BROAD_INDEX, AssetClass, symbol_info
from app.core import combined, dip, setups, young_listing
from app.core.strategies import STRATEGIES, by_holding_time, current_states, deep_fall_state, events, verdict
from app.services import holding
from app.services.market_hours import session_after
from app.services.market_provider import RECHECK, estimated, get_bars, is_current

log = logging.getLogger(__name__)
TTL_SECONDS = 600
DAILY_BARS = 1500
_cache: dict[str, tuple[float, dict]] = {}
_lock = threading.Lock()  # requests arriving together share one calculation


def strategy_states(symbol: str, asset_class: AssetClass) -> dict:
    daily = get_bars(symbol, asset_class, "1d", DAILY_BARS)
    states = current_states(daily)
    close = float(daily["close"].iloc[-1])
    young = young_listing.analyze(daily)
    if young:  # when each rule gets enough history, on the exchange's calendar
        last = daily.index[-1]
        young["rules_ready"] = [
            {"id": s.id, "name": s.name, "bars": s.min_bars,
             "date": session_after(symbol, asset_class, last, s.min_bars - len(daily))}
            for s in sorted(STRATEGIES, key=lambda s: s.min_bars) if s.min_bars > len(daily)
        ]
    longer = holding.rules(symbol, asset_class, daily)
    # Until the trend rules (200 sessions) are ready, the new-listing reading gives the verdict.
    v = young["verdict"] if young and len(daily) < 200 else verdict(states, close)
    return {
        "bar_ts": daily.index[-1].isoformat(),
        "stale": not is_current(symbol, "1d"),
        # built from hourly prices, only days that the source can still send
        "estimated_days": [d.date().isoformat() for d in estimated(symbol, daily.tail(RECHECK["1d"]))[-3:]],
        "close": close,
        "verdict": v,
        "holding_times": by_holding_time(states, longer["monthly"], longer["long"], symbol in BROAD_INDEX),
        "longer": longer,
        "sell_prices": holding.sell_prices(symbol, asset_class, daily, states, v, longer),
        "buy_prices": holding.buy_prices(symbol, asset_class, daily, states, v, longer),
        "young": young,
        "vertical_rise": setups.vertical_rise(daily, asset_class),
        "spark": [round(float(x), 6) for x in daily["close"].tail(120)],  # ~6 months of daily closes
        "history_bars": len(daily),
        "long_count": sum(s["in_position"] for s in states),
        "ready_count": sum(s["ready"] for s in states),
        "strategies": states,
        "test_signal": deep_fall_state(daily, asset_class),
        "combined_test": _combined_test(symbol, daily),
        "dip_test": dip.state(symbol, daily),
        "events": events(daily),
        "moves": holding.past_moves(symbol, asset_class, daily, longer),
    }


def _combined_test(symbol: str, daily: pd.DataFrame) -> dict | None:
    if symbol not in BROAD_INDEX:
        return None
    try:
        return combined.state(daily, get_bars("^GSPC", "INDEX", "1d", DAILY_BARS))
    except Exception:  # the trial must not hide the advice
        log.warning("combined signal failed for %s", symbol, exc_info=True)
        return None


def _row(symbol: str, asset_class: AssetClass) -> dict:
    info = symbol_info(symbol, asset_class)
    base = {"symbol": symbol, "asset_class": asset_class, **{k: info[k] for k in ("name", "exchange", "currency")}}
    try:
        st = strategy_states(symbol, asset_class)
    except Exception as e:  # one failing data source must not hide the other symbols
        log.warning("analysis failed for %s", symbol, exc_info=True)
        return base | {"error": str(e) or type(e).__name__}
    keep = ("id", "name", "action", "in_position", "guidance", "ready")
    for chart_only in ("events", "moves"):  # keeps the overview small
        st.pop(chart_only, None)
    return base | {**st, "strategies": [{k: s[k] for k in keep} for s in st["strategies"]], "error": None}


def overview(watchlist: dict[str, AssetClass]) -> list[dict]:
    with _lock:
        now = time.monotonic()
        stale = [s for s in watchlist if s not in _cache or now - _cache[s][0] > TTL_SECONDS]
        if stale:
            with ThreadPoolExecutor(max_workers=min(8, len(stale))) as pool:
                for symbol, row in zip(stale, pool.map(lambda s: _row(s, watchlist[s]), stale)):
                    # failures are retried after a minute instead of the full TTL, rows from saved bars at once
                    age = 60 - TTL_SECONDS if row["error"] else float("-inf") if row.get("stale") else 0
                    _cache[symbol] = (now + age, row)
        return [_cache[s][1] for s in watchlist]


def warm_up(load_watchlist: Callable[[], dict[str, AssetClass]]) -> None:
    """Fill the overview right after startup, so the first page load does not wait for the data sources."""
    t = time.monotonic()
    try:
        watchlist = load_watchlist()
        overview(watchlist)
    except Exception:
        log.warning("analysis warm-up failed", exc_info=True)
    else:
        log.info("analysis warm-up: %d symbols in %.1f s", len(watchlist), time.monotonic() - t)
