"""EUR/USD daily rates for showing prices in the other currency. Rate = USD per 1 EUR."""

import time

import numpy as np
import pandas as pd

from app.config import settings
from app.services import bar_store, source

TTL_SECONDS = 3600.0
_cache: tuple[float, pd.Series] | None = None
SUPPORTED = ("USD", "EUR")
PAIR = "EURUSD=X"


def eurusd() -> pd.Series:
    """Daily EUR/USD closes indexed by UTC date, oldest first. The saved rates when the source does not answer."""
    global _cache
    now = time.monotonic()
    if _cache and now - _cache[0] < TTL_SECONDS:
        return _cache[1]
    if settings.data_mode == "demo":
        end = pd.Timestamp(settings.demo_now or pd.Timestamp.now(tz="UTC")).normalize()
        idx = pd.date_range(end=end, periods=2000, freq="D")
        rates = pd.Series(1.08 + 0.03 * np.sin(np.arange(len(idx)) / 60), index=idx)
    else:
        try:
            rates = source.call("stock", PAIR, _fetch)
        except source.SourceDown:
            rates = bar_store.load(PAIR, "1d")["close"]
            if rates.empty:
                raise
            return rates  # not kept in memory, so the next call tries the source again
    rates.index = rates.index.tz_convert("UTC") if rates.index.tz else rates.index.tz_localize("UTC")
    rates = rates.sort_index()
    _cache = (now, rates)
    return rates


def _fetch() -> pd.Series:
    from app.services.market_provider import _clean, _yfinance_bars

    df = _clean(_yfinance_bars(PAIR, "1d"))
    if df.empty:
        raise source.SourceDown(PAIR)
    bar_store.save(PAIR, "1d", df, replace_all=True)
    return df["close"]


def factors(index: pd.DatetimeIndex, source: str, target: str) -> pd.Series:
    """Multiplier per bar that converts prices from `source` to `target` currency, using each day's rate."""
    if source == target:
        return pd.Series(1.0, index=index)
    if {source, target} != set(SUPPORTED):
        raise ValueError(f"cannot convert {source} to {target}")
    rates = eurusd()
    # Rate of the last day at or before the bar; bars older than the rate history use the first rate.
    per_bar = rates.reindex(rates.index.union(index)).ffill().bfill().reindex(index)
    return per_bar if source == "EUR" else 1.0 / per_bar
