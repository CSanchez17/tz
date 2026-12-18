"""Exchange session handling via exchange_calendars (handles DST, holidays and half days).
US symbols use the NYSE calendar; suffixed tickers such as EUNL.DE use their own exchange."""

from datetime import datetime, timedelta, timezone
from functools import lru_cache

import pandas as pd

from app.config import EXCHANGES


@lru_cache(maxsize=8)
def _calendar(code: str):
    import exchange_calendars as xcals

    return xcals.get_calendar(code)


def calendar_code(symbol: str) -> str:
    for suffix, (code, _, _) in EXCHANGES.items():
        if symbol.endswith(suffix):
            return code
    return "XNYS"


def regular_hours_only(df: pd.DataFrame, symbol: str = "") -> pd.DataFrame:
    """Keep hourly bars that overlap the regular session: bars aligned on the hour (9:00 ET holds the 9:30 open)
    and bars aligned on the open (yfinance's 15:30 ET bar holds the last half hour) both count."""
    cal = _calendar(calendar_code(symbol))
    mask = [cal.is_open_on_minute(ts) or cal.is_open_on_minute(ts + timedelta(minutes=30)) for ts in df.index]
    return df[mask]


def stock_scan_due(symbol: str = "", now: datetime | None = None) -> bool:
    """True while the symbol's exchange is open and for 70 minutes after the close (last bar)."""
    now = now or datetime.now(timezone.utc)
    cal = _calendar(calendar_code(symbol))
    return cal.is_open_on_minute(now) or cal.is_open_on_minute(now - timedelta(minutes=70))
