"""Chart patterns per symbol and chart view, for the chart, the chart reading and the Patterns tab.

Hour uses hourly bars, All weekly ones. Day, month and year all use daily bars: month keeps what started in the last
30 days, year keeps the large patterns (two months or longer) of the last year.
"""

import logging
from concurrent.futures import ThreadPoolExecutor

import pandas as pd

from app.config import AssetClass
from app.core import pattern_library as library
from app.core import patterns
from app.services.market_provider import all_history, get_bars, is_current

PERIODS = ("1h", "1d", "1M", "1Y")  # without All: its weekly bars are loaded only when that view is opened
HOURLY_BARS = 500
DAILY_BARS = 1500
WEEKLY_BARS = 1000
EXAMPLES = 3
YEAR_MIN_SHARE = 1 / 6  # of the bars of a year

log = logging.getLogger(__name__)
_cache: dict[tuple[str, str], tuple[tuple, list[patterns.Find]]] = {}


def _finds(symbol: str, asset_class: AssetClass, timeframe: str) -> tuple[pd.DataFrame, list[patterns.Find]]:
    if timeframe == "1w":
        df = all_history(symbol, asset_class, WEEKLY_BARS)
    else:
        df = get_bars(symbol, asset_class, timeframe, HOURLY_BARS if timeframe == "1h" else DAILY_BARS)  # type: ignore[arg-type]
    if df.empty:
        return df, []
    version = (df.index[0], df.index[-1], float(df["close"].iloc[-1]))
    hit = _cache.get((symbol, timeframe))
    if hit is None or hit[0] != version:
        hit = _cache[(symbol, timeframe)] = (version, patterns.find(df))
    return df, hit[1]


def view(df: pd.DataFrame, f: patterns.Find) -> dict:
    """One pattern as the screen needs it. `up` and `down` are the closes that decide it: today's while it is open."""
    n = len(df)
    at = f.decided if f.decided is not None else n - 1

    def point(i: int, price: float) -> dict:
        return {"time": df.index[i].isoformat(), "price": float(price)}

    # The lines are drawn up to the bar that decided the pattern, or up to today.
    edges = [f.up, f.down] if len(f.lines) == 2 else [f.up if f.bias >= 0 else f.down] if f.lines else []
    group = library.BY_ID[f.id].group
    outline = f.points if group in ("reversal", "harmonic") or "cup" in f.id else []
    target = f.target
    if f.status == "forming" and f.bias and f.height is not None:
        target = (f.up if f.bias > 0 else f.down).at(at) + f.bias * f.height
    return {
        "id": f.id,
        "name": library.BY_ID[f.id].name,
        "candle": patterns.is_candle(f),
        "bias": f.bias,
        "status": f.status,
        "direction": f.direction,
        "start": df.index[f.start].isoformat(),
        "end": df.index[f.end].isoformat(),
        "decided": df.index[f.decided].isoformat() if f.decided is not None else None,
        "up": f.up.at(at),
        "down": f.down.at(at),
        "target": target if target is None or target > 0 else None,
        "result": f.result,
        "outline": [point(i, p) for i, p in f.points] if outline else [],
        "lines": [[point(line[0][0], edge.at(line[0][0])), point(at, edge.at(at))]
                  for line, edge in zip(f.lines, edges, strict=True) if at > line[0][0]],
    }


def for_symbol(symbol: str, asset_class: AssetClass, periods: tuple[str, ...] = PERIODS) -> dict:
    """`patterns` per view, and `saved_until` with the last bar of each view that rests on saved prices: a single
    missing day can turn an open pattern into a failed one, so the screen has to say it."""
    out: dict[str, list[dict]] = {}
    saved: dict[str, str] = {}
    for period in periods:
        timeframe = {"1h": "1h", "All": "1w"}.get(period, "1d")
        df, finds = _finds(symbol, asset_class, timeframe)
        if not df.empty and not is_current(symbol, timeframe):
            saved[period] = df.index[-1].isoformat()
        n = len(df)
        shortest, longest = 0, None
        if n and period in ("1M", "1Y"):
            days = 30 if period == "1M" else 365
            longest = n - 1 - int(df.index.searchsorted(df.index[-1] - pd.Timedelta(days=days)))
            shortest = int(longest * YEAR_MIN_SHARE) if period == "1Y" else 0
        out[period] = [view(df, f) for f in patterns.current(finds, n, shortest, longest)]
    return {"patterns": out, "saved_until": saved}


def for_watchlist(watchlist: dict[str, AssetClass]) -> list[dict]:
    def row(symbol: str) -> dict:
        try:
            return {"symbol": symbol, **for_symbol(symbol, watchlist[symbol]), "error": None}
        except Exception:  # one symbol without data must not empty the table
            log.warning("no patterns for %s", symbol, exc_info=True)
            return {"symbol": symbol, "patterns": None, "saved_until": {}, "error": "No price data right now"}

    if not watchlist:
        return []
    with ThreadPoolExecutor(max_workers=min(8, len(watchlist))) as pool:
        return list(pool.map(row, watchlist))


def _bars(df: pd.DataFrame) -> list[dict]:
    return [{"time": t.isoformat(), "open": float(o), "high": float(h), "low": float(l), "close": float(c)}
            for t, o, h, l, c in zip(df.index, df["open"], df["high"], df["low"], df["close"], strict=True)]


def catalog() -> dict:
    """The library: every pattern with its drawn example and how it did in the test."""
    entries = []
    for e in library.ENTRIES:
        df, f = library.example(e.id)
        bars = df.iloc[f.start - 8: f.end + 8] if patterns.is_candle(f) else df  # few bars, so the candles are large
        entries.append({"id": e.id, "name": e.name, "also": e.also, "group": e.group, "bias": e.bias, "looks": e.looks,
                        "confirm": e.confirm, "cancel": e.cancel, "stats": library.stats(e.id),
                        "example": {"bars": _bars(bars), "pattern": view(df, f)}})
    return {"groups": library.GROUPS, "entries": entries}


def real_examples(id: str, watchlist: dict[str, AssetClass]) -> list[dict]:
    """The latest decided cases on the watched symbols' daily bars, one per symbol, good and bad ones alike."""
    found = []
    for symbol, asset_class in watchlist.items():
        try:
            df, finds = _finds(symbol, asset_class, "1d")
        except Exception:
            log.warning("no examples from %s", symbol, exc_info=True)
            continue
        cases = [f for f in finds if f.id == id and f.decided is not None and f.result != "open"]
        if cases:
            found.append((df.index[cases[-1].decided], symbol, df, cases[-1]))
    found.sort(key=lambda x: x[0], reverse=True)
    out = []
    for _, symbol, df, f in found[:EXAMPLES]:
        span = f.end - f.start
        part = df.iloc[max(0, f.start - max(10, span // 3)): f.decided + max(10, span // 2)]
        out.append({"symbol": symbol, "bars": _bars(part), "pattern": view(df, f)})
    return out
