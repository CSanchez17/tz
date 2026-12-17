"""US equity session handling via the NYSE calendar (handles DST, holidays and half days)."""

from datetime import datetime, timedelta, timezone
from functools import lru_cache

import pandas as pd


@lru_cache(maxsize=1)
def _nyse():
    import exchange_calendars as xcals

    return xcals.get_calendar("XNYS")


def regular_hours_only(df: pd.DataFrame) -> pd.DataFrame:
    """Keep hourly bars that overlap the regular session (the 9:00 ET bar contains the 9:30 open)."""
    cal = _nyse()
    mask = [cal.is_open_on_minute(ts + timedelta(minutes=30)) for ts in df.index]
    return df[mask]


def stock_scan_due(now: datetime | None = None) -> bool:
    """True while the market is open and for 70 minutes after the close (last bar)."""
    now = now or datetime.now(timezone.utc)
    cal = _nyse()
    return cal.is_open_on_minute(now) or cal.is_open_on_minute(now - timedelta(minutes=70))
