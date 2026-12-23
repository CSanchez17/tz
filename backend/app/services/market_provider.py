"""OHLCV providers. All return DataFrame[open, high, low, close, volume] indexed by bar open time (UTC),
containing only closed bars."""

import hashlib
import logging
import time
from concurrent.futures import ThreadPoolExecutor
from functools import lru_cache
from datetime import datetime, timedelta, timezone
from typing import Literal

import httpx
import numpy as np
import pandas as pd

from app.config import AssetClass, settings
from app.services import backup_prices, bar_store, estimated_days, source
from app.services.market_hours import regular_hours_only

Timeframe = Literal["1h", "1d", "1w"]  # 1w is only the chart's "All" view: downloaded when it is opened, never ahead
TF_DELTA = {"1h": timedelta(hours=1), "1d": timedelta(days=1), "1w": timedelta(weeks=1)}
COLUMNS = ["open", "high", "low", "close", "volume"]


CACHE_TTL = {"1h": 60.0, "1d": 300.0, "1w": 3600.0}  # seconds; short against the bar length, so nothing is lost
FULL_HISTORY = {"1h": 2000, "1d": 2000, "1w": 5200}  # bars asked for when nothing is stored yet (yfinance sends its whole period)
RECHECK = {"1h": 1, "1d": 10, "1w": 1}  # last stored bars asked for again: Yahoo sometimes sends a day later than the next one
ADJUSTED = 0.01  # the last stored close moved by more than 1 %: the source re-based its history (split)
_cache: dict[tuple, tuple[float, pd.DataFrame]] = {}  # (when the source confirmed them, bars)
NEVER = float("-inf")  # bars read back from the database, not confirmed by the source since the start
log = logging.getLogger(__name__)


def source_of(asset_class: AssetClass) -> str:
    return "crypto" if asset_class == "CRYPTO" else "stock"


def get_bars(
    symbol: str, asset_class: AssetClass, timeframe: Timeframe, limit: int = 300, wait: float = source.WAIT
) -> pd.DataFrame:
    """The last `limit` closed bars. When the source does not answer within `wait` seconds the saved bars are
    returned (see is_current); SourceDown is raised only when nothing is saved."""
    if settings.data_mode == "demo":
        return _fetch_bars(symbol, asset_class, timeframe, limit)
    key = (symbol, timeframe)
    if key not in _cache:
        _cache.setdefault(key, (NEVER, bar_store.load(symbol, timeframe)))
    fetched, df = _cache[key]
    if time.monotonic() - fetched >= CACHE_TTL[timeframe]:

        def update() -> pd.DataFrame:
            bars = _update(symbol, asset_class, timeframe, df)
            _cache[key] = (time.monotonic(), bars)
            return bars

        try:
            df = source.call(source_of(asset_class), key, update, wait if len(df) else source.FIRST_WAIT)
        except source.NoData:
            if source.is_down(source_of(asset_class)):  # an empty answer means nothing without a connection
                raise source.SourceDown(symbol) from None
        except source.SourceDown as e:
            if df.empty:
                raise
            log.warning("no update for %s %s, serving %d saved bars: %s", symbol, timeframe, len(df), e.__cause__ or e)
        if timeframe == "1d" and backup_prices.covers(symbol, asset_class):
            df = _fill_missing_days(symbol, df, wait)
    if timeframe == "1d" and asset_class != "CRYPTO" and symbol not in estimated_days.NOT_FOR:
        df = _estimate_missing_days(symbol, asset_class, df, wait)
    return drop_open_bar(df, timeframe).tail(limit)


def _fill_missing_days(symbol: str, df: pd.DataFrame, wait: float) -> pd.DataFrame:
    """Ask the second source for recent days without a bar. The usual source replaces them if it sends them later."""
    missing = backup_prices.missing_days(symbol, df, RECHECK["1d"])
    if missing.empty:
        return df

    def update() -> pd.DataFrame:
        bars = backup_prices.fill(symbol, df, missing)
        log.info("%s: %d missing day(s) filled from the second source", symbol, len(bars) - len(df))
        bar_store.save(symbol, "1d", bars[bars.index >= missing[0]])
        complete = missing.isin(bars.index).all()  # then as good as confirmed by the usual source
        _cache[(symbol, "1d")] = (time.monotonic() if complete else _cache[(symbol, "1d")][0], bars)
        return bars

    try:
        return source.call("backup", symbol, update, wait)
    except source.SourceDown as e:
        log.warning("%s: %d day(s) still missing: %s", symbol, len(missing), e.__cause__ or e)
        return df


def _estimate_missing_days(symbol: str, asset_class: AssetClass, df: pd.DataFrame, wait: float) -> pd.DataFrame:
    """Days that no source has yet, built from hourly bars. Never saved, so the real bar takes over when it arrives."""
    missing = backup_prices.missing_days(symbol, df, estimated_days.WINDOW)
    if missing.empty:
        return df
    try:
        hourly = get_bars(symbol, asset_class, "1h", FULL_HISTORY["1h"], wait)
    except (source.SourceDown, source.NoData):
        return df
    return estimated_days.add(symbol, df, hourly, missing)


def estimated(symbol: str, daily: pd.DataFrame) -> list[pd.Timestamp]:
    """The days of `daily` (from get_bars) that are built from hourly bars."""
    if settings.data_mode == "demo" or (symbol, "1d") not in _cache:
        return []
    return list(daily.index.difference(_cache[(symbol, "1d")][1].index))


def all_history(symbol: str, asset_class: AssetClass, limit: int) -> pd.DataFrame:
    """Weekly bars over the whole life of the symbol. The days since the last closed week are added as a last,
    unfinished week, so the chart ends at the latest daily close."""
    daily = get_bars(symbol, asset_class, "1d", FULL_HISTORY["1d"])
    weekly = get_bars(symbol, asset_class, "1w", limit)
    if weekly.empty:
        if len(daily) > 14:  # more than a new listing without a closed week: the source failed
            raise source.SourceDown(f"no weekly bars for {symbol}")
        return _weeks(daily)
    start = (weekly.index[-1] + TF_DELTA["1w"]).normalize()
    return pd.concat([weekly, _weeks(daily[daily.index >= start], start)]).tail(limit)


def _weeks(daily: pd.DataFrame, start: pd.Timestamp | None = None) -> pd.DataFrame:
    """Daily bars joined into weeks counted from `start` (default: Monday of the first bar's week)."""
    if daily.empty:
        return daily
    first = daily.index[0].normalize()
    # 168h, not 7D: pandas ignores the origin for day steps
    weeks = daily.resample("168h", origin=start or first - timedelta(days=first.weekday()))
    how = {"open": "first", "high": "max", "low": "min", "close": "last", "volume": "sum"}
    return weeks.agg(how).dropna(subset=["close"])


def is_current(symbol: str, timeframe: Timeframe) -> bool:
    """False when the last get_bars had to fall back on saved bars."""
    if settings.data_mode == "demo":
        return True
    fetched = _cache.get((symbol, timeframe), (NEVER, None))[0]
    return time.monotonic() - fetched < CACHE_TTL[timeframe] + source.WAIT


def refresh(symbols: dict[str, AssetClass], wait: float = 15.0) -> set[str]:
    """Update hourly and daily bars together; returns the symbols whose bars are up to date afterwards."""

    def update(symbol: str) -> bool:
        try:
            for timeframe in ("1h", "1d"):
                get_bars(symbol, symbols[symbol], timeframe, 1, wait)
                if not is_current(symbol, timeframe):
                    return False
        except Exception:
            log.warning("update failed for %s", symbol, exc_info=True)
            return False
        return True

    if not symbols:
        return set()
    with ThreadPoolExecutor(max_workers=min(8, len(symbols))) as pool:
        return {s for s, ok in zip(symbols, pool.map(update, symbols)) if ok}


def saved_until(asset_class_of: dict[str, AssetClass], name: str) -> datetime | None:
    """Close time of the newest saved hourly bar among the symbols of one source."""
    ends = [
        _cache[(s, "1h")][1].index[-1] + TF_DELTA["1h"]
        for s, ac in asset_class_of.items()
        if source_of(ac) == name and (s, "1h") in _cache and len(_cache[(s, "1h")][1])
    ]
    return max(ends).to_pydatetime() if ends else None


def _update(symbol: str, asset_class: AssetClass, timeframe: Timeframe, stored: pd.DataFrame) -> pd.DataFrame:
    """Stored bars plus the ones the source closed since the last stored bar.

    The fetch starts RECHECK bars back, so a day the source left out at first is filled in later; a stored day it
    leaves out now is kept. The bars fetched again replace the stored copies. When none of them comes back (a gap the
    source can no longer fill) or the latest one's close moved (a split re-based the history), the whole history is
    fetched again instead. No bars at all means that the source failed: yfinance reports
    connection errors as an empty result.
    """
    if not stored.empty:
        start = stored.index[-min(RECHECK[timeframe], len(stored))]
        new = _clean(_fetch_bars(symbol, asset_class, timeframe, FULL_HISTORY[timeframe], since=start))
        if new.empty:
            raise source.SourceDown(f"no bars for {symbol} {timeframe}")
        shared = new.index.intersection(stored.index)  # not only `since`: that day may come from the second source
        if len(shared) and abs(new.at[shared[-1], "close"] / stored.at[shared[-1], "close"] - 1) <= ADJUSTED:
            new = new[new.index >= start]
            bars = pd.concat([stored[~stored.index.isin(new.index)], new]).sort_index()
            bar_store.save(symbol, timeframe, bars[bars.index >= start])
            return bars
    full = _clean(_fetch_bars(symbol, asset_class, timeframe, FULL_HISTORY[timeframe]))
    if full.empty:
        if stored.empty:
            raise source.NoData(f"no bars for {symbol} {timeframe}")
        raise source.SourceDown(f"no bars for {symbol} {timeframe}")
    bar_store.save(symbol, timeframe, full, replace_all=True)
    return full


def _clean(df: pd.DataFrame) -> pd.DataFrame:
    df = df[COLUMNS].dropna(subset=["open", "high", "low", "close"]).astype(float)
    df["volume"] = df["volume"].fillna(0.0)
    return df[~df.index.duplicated(keep="last")].sort_index()


def _fetch_bars(
    symbol: str, asset_class: AssetClass, timeframe: Timeframe, limit: int, since: pd.Timestamp | None = None
) -> pd.DataFrame:
    """Closed bars from the source: the last `limit`, or with `since` the ones from that bar open time on."""
    if settings.data_mode == "demo":
        df = demo_bars(symbol, timeframe, limit, settings.demo_now)
    elif asset_class == "CRYPTO":
        df = _ccxt_bars(symbol, timeframe, limit, since)
    else:
        us_listed = not any(c in symbol for c in ".^")  # Alpaca serves US-listed stocks and ETFs only
        use_alpaca = settings.alpaca_api_key and us_listed
        df = _alpaca_bars(symbol, timeframe, limit, since) if use_alpaca else _yfinance_bars(symbol, timeframe, since)
        if timeframe == "1h":
            df = regular_hours_only(df, symbol)
    df = drop_open_bar(df, timeframe)
    return df[df.index >= since] if since is not None else df.tail(limit)


def drop_open_bar(df: pd.DataFrame, timeframe: Timeframe, now: datetime | None = None) -> pd.DataFrame:
    now = now or datetime.now(timezone.utc)
    return df[df.index + TF_DELTA[timeframe] <= now]


@lru_cache(maxsize=4)
def _exchange(name: str):
    """One client per exchange for the whole process: a new one downloads the market list again (~1.5 s on
    Kraken) and starts its rate limiter from zero."""
    import ccxt

    return getattr(ccxt, name)({"enableRateLimit": True})


def _ccxt_bars(symbol: str, timeframe: Timeframe, limit: int, since: pd.Timestamp | None = None) -> pd.DataFrame:
    from ccxt import BadSymbol

    exchange = _exchange(settings.crypto_exchange)
    # Kraken's `since` is exclusive: start one bar earlier so the `since` bar itself comes back
    since_ms = int((since - TF_DELTA[timeframe]).timestamp() * 1000) if since is not None else None
    try:
        rows = exchange.fetch_ohlcv(symbol, timeframe=timeframe, since=since_ms, limit=limit + 1)
    except BadSymbol as e:
        raise source.NoData(str(e)) from e
    df = pd.DataFrame(rows, columns=["ts", *COLUMNS])
    df.index = pd.to_datetime(df.pop("ts"), unit="ms", utc=True)
    return df


def _alpaca_bars(symbol: str, timeframe: Timeframe, limit: int, since: pd.Timestamp | None = None) -> pd.DataFrame:
    # Calendar days to cover `limit` bars: ~252 trading days/year; hourly bars include extended hours (>= 7/day).
    # 7 regular-session bars per day, 5 days per week
    trading_days = {"1h": limit // 7 + 1, "1d": limit, "1w": limit * 5}[timeframe]
    days_back = int(trading_days * 365 / 252) + 7
    params = {
        "symbols": symbol,
        "timeframe": {"1h": "1Hour", "1d": "1Day", "1w": "1Week"}[timeframe],
        "start": (since or datetime.now(timezone.utc) - timedelta(days=days_back)).strftime("%Y-%m-%d"),
        "limit": 10_000,  # hourly bars include extended hours, filtered later
        "adjustment": "split",
        "feed": settings.alpaca_feed,
        "sort": "desc",
    }
    headers = {"APCA-API-KEY-ID": settings.alpaca_api_key, "APCA-API-SECRET-KEY": settings.alpaca_secret_key}
    r = httpx.get("https://data.alpaca.markets/v2/stocks/bars", params=params, headers=headers, timeout=30)
    r.raise_for_status()
    bars = (r.json().get("bars") or {}).get(symbol, [])
    df = pd.DataFrame(
        {"open": [b["o"] for b in bars], "high": [b["h"] for b in bars], "low": [b["l"] for b in bars],
         "close": [b["c"] for b in bars], "volume": [float(b["v"]) for b in bars]},
        index=pd.to_datetime([b["t"] for b in bars], utc=True),
    )
    return df.sort_index()


@lru_cache(maxsize=1)
def _yf():
    """Import yfinance once and create its time-zone cache folder up front: parallel quote threads otherwise race
    to create it ("File exists") and yfinance falls back to running without the cache."""
    import os
    import tempfile

    import yfinance as yf

    path = os.path.join(tempfile.gettempdir(), "py-yfinance")
    os.makedirs(path, exist_ok=True)
    yf.set_tz_cache_location(path)
    return yf


def _yfinance_bars(symbol: str, timeframe: Timeframe, since: pd.Timestamp | None = None) -> pd.DataFrame:
    """Development fallback only: unofficial source, not licensed for commercial use. Hourly bars reach back 730 days."""
    yf = _yf()

    window = {"period": {"1h": "730d", "1d": "5y", "1w": "max"}[timeframe]}
    if since is not None and (timeframe != "1h" or datetime.now(timezone.utc) - since < timedelta(days=720)):
        window = {"start": since.strftime("%Y-%m-%d")}
    df = yf.download(
        symbol, interval="1wk" if timeframe == "1w" else timeframe, auto_adjust=False, progress=False,
        multi_level_index=False, **window,
    )
    df = df.rename(columns=str.lower)[COLUMNS]
    df.index = df.index.tz_convert("UTC") if df.index.tz else df.index.tz_localize("UTC")
    return df


# ---------------------------------------------------------------------------------------------------------
# Demo data: deterministic series that exercise every branch of the playbook without network access.
#   DEMO         daily uptrend below an older high, 1h pullback to EMA20 on low volume + high-volume trigger -> LONG
#   CHOP         sideways around EMA200 -> no daily bias
#   DEMOCOIN/USD crypto downtrend -> short bias, but crypto spot is LONG-only -> no trade
#   BREAKOUT     sideways daily range, last day breaks the 55-day high -> Donchian strategy BUY alert
#   NEWIPO       not in the demo watchlist (tests add it): listed 21 sessions ago, sell-off after the first day,
#                then a run-up to a new high -> new-listing reading instead of the daily rules
# ---------------------------------------------------------------------------------------------------------


def demo_bars(symbol: str, timeframe: Timeframe, limit: int = 300, now: datetime | None = None) -> pd.DataFrame:
    now = now or datetime.now(timezone.utc)
    if timeframe == "1w":
        return _weeks(demo_bars(symbol, "1d", DEMO_DAYS, now)).tail(limit)
    step = TF_DELTA[timeframe]
    if timeframe == "1h":
        last_open = now.replace(minute=0, second=0, microsecond=0) - step
    else:
        last_open = now.replace(hour=0, minute=0, second=0, microsecond=0) - step
    n = max(limit, 320)
    index = pd.date_range(end=last_open, periods=n, freq=step)
    seed = int(hashlib.sha256(f"{symbol}:{timeframe}".encode()).hexdigest()[:8], 16)
    rng = np.random.default_rng(seed)
    close, volume = _demo_path(symbol, timeframe, n, rng)
    noise = np.abs(rng.normal(0, 0.15, n))
    opens = np.r_[close[0], close[:-1]]
    df = pd.DataFrame(
        {"open": opens, "high": np.maximum(opens, close) + noise, "low": np.minimum(opens, close) - noise,
         "close": close, "volume": volume},
        index=index,
    )
    if symbol == "NEWIPO":  # a recent listing: only the last 21 days (or their hours) exist
        df = df[df.index > index[-1] - pd.Timedelta(days=NEWIPO_SESSIONS)]
    return df.tail(limit)


NEWIPO_SESSIONS = 21
DEMO_DAYS = 3650  # length of the weekly demo history
# closes shaped like a real 2026 listing: first-day drop, a low in week two, then a steady run to a new high
_NEWIPO = [97.2, 88.9, 87.6, 81.9, 82.8, 91.9, 106.5, 110.8, 111.8, 121.0, 126.0, 115.7, 116.8, 118.5, 116.2,
           121.6, 123.2, 129.2, 131.4, 137.5, 155.1]


def _demo_path(symbol: str, timeframe: Timeframe, n: int, rng: np.random.Generator) -> tuple[np.ndarray, np.ndarray]:
    t = np.arange(n)
    volume = np.full(n, 1_000.0) * rng.uniform(0.9, 1.1, n)
    if symbol == "DEMO" and timeframe == "1d":
        # old high at 130, sell-off to 95, steady recovery to ~115 (HH/HL), resistance left at 130
        path = np.interp(t, [0, 120, 180, n - 1], [80, 130, 95, 115])
        return path + np.sin(t / 3) * 0.8, volume
    if symbol == "DEMO" and timeframe == "1h":
        path = np.interp(t, [0, n - 1], [108, 116]) + np.sin(t / 4) * 0.3
        k = settings.pullback_bars
        last = path[-k - 2]
        path[-k - 1 : -1] = last - np.linspace(0.5, 1.2, k)  # pullback toward EMA20
        volume[-k - 1 : -1] = 450.0  # contracting volume
        path[-1] = path[-2] + 0.9  # trigger candle
        volume[-1] = 3_000.0  # volume expansion
        return path, volume
    if symbol == "BREAKOUT" and timeframe == "1d":
        # range-bound, then the last closed day breaks out above the 55-day high -> Donchian BUY alert
        path = 50 + np.sin(t / 4) * 1.5
        path[-1] = path[-60:-1].max() + 3
        volume[-1] = 2_500.0
        return path, volume
    if symbol == "BREAKOUT":
        return 54 + np.sin(t / 6) * 0.4 + rng.normal(0, 0.05, n), volume
    if symbol == "NEWIPO" and timeframe == "1d":
        path = np.full(n, _NEWIPO[0])
        path[-NEWIPO_SESSIONS:] = _NEWIPO
        volume[-NEWIPO_SESSIONS:] *= 3
        return path, volume
    if symbol == "NEWIPO":
        return np.interp(t, [0, n - 1], [130, 155]) + np.sin(t / 4) * 1.5, volume
    if symbol == "^VIX":
        return 17 + np.sin(t / 9) * 3 + rng.normal(0, 0.3, n), volume
    if symbol == "DEMOCOIN/USD":
        return np.interp(t, [0, n - 1], [60_000, 40_000]) + np.sin(t / 5) * 300, volume
    return 100 + np.sin(t / 6) * 3 + rng.normal(0, 0.3, n), volume
