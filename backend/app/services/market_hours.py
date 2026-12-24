"""Exchange session handling via exchange_calendars (handles DST, holidays and half days).
US symbols use the NYSE calendar; suffixed tickers such as EUNL.DE use their own exchange."""

from datetime import date, datetime, timedelta, timezone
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


def is_open(symbol: str, now: datetime) -> bool:
    return bool(_calendar(calendar_code(symbol)).is_open_on_minute(now))


def stock_scan_due(symbol: str = "", now: datetime | None = None) -> bool:
    """True while the symbol's exchange is open and for 70 minutes after the close (last bar)."""
    now = now or datetime.now(timezone.utc)
    cal = _calendar(calendar_code(symbol))
    return cal.is_open_on_minute(now) or cal.is_open_on_minute(now - timedelta(minutes=70))


def last_session(now: datetime | None = None) -> date:
    """The latest NYSE trading day that closed at least 45 minutes ago (its daily bars are final by then)."""
    now = pd.Timestamp(now or datetime.now(timezone.utc)) - pd.Timedelta(minutes=45)
    return _calendar("XNYS").previous_close(now).date()


def sessions(symbol: str, start: pd.Timestamp, end: pd.Timestamp) -> pd.DatetimeIndex:
    """Trading days of the symbol's exchange from `start` to `end`, as midnight UTC."""
    days = _calendar(calendar_code(symbol)).sessions_in_range(start.tz_localize(None), end.tz_localize(None))
    return days.tz_localize("UTC")


def session_hours(symbol: str, day: pd.Timestamp) -> tuple[pd.Timestamp, pd.Timestamp] | None:
    """Open and close (UTC) of a trading day. None on other days: the VIX, for example, also has prices on holidays."""
    cal, session = _calendar(calendar_code(symbol)), day.tz_localize(None)
    if not cal.is_session(session):
        return None
    return cal.session_open(session), cal.session_close(session)


def month_end(symbol: str, asset_class: str, day: str | None) -> str | None:
    """Last trading day of the month of `day`. None past the calendar's end."""
    if day is None:
        return None
    start = pd.Timestamp(day).replace(day=1)
    end = start + pd.offsets.MonthEnd(1)
    if asset_class == "CRYPTO":
        return end.date().isoformat()
    cal = _calendar(calendar_code(symbol))
    if end > cal.last_session:
        return None
    return cal.date_to_session(end, direction="previous").date().isoformat()


def coming_month_ends(symbol: str, asset_class: str, last: pd.Timestamp, months: int = 7) -> list[tuple[str, int]]:
    """The next month ends after `last`, each with the number of trading days until then."""
    out: list[tuple[str, int]] = []
    day = session_after(symbol, asset_class, last, 1)
    while day and len(out) < months and (end := month_end(symbol, asset_class, day)):
        stop = pd.Timestamp(end, tz="UTC")
        days = (stop - last).days if asset_class == "CRYPTO" else len(sessions(symbol, last + pd.Timedelta(days=1), stop))
        out.append((end, days))
        day = session_after(symbol, asset_class, stop, 1)
    return out


def session_after(symbol: str, asset_class: str, last: pd.Timestamp, sessions: int) -> str | None:
    """Date of the trading day `sessions` days after `last` (crypto trades every day). None past the calendar's end."""
    if sessions <= 0:
        return last.date().isoformat()
    if asset_class == "CRYPTO":
        return (last + pd.Timedelta(days=sessions)).date().isoformat()
    try:
        cal = _calendar(calendar_code(symbol))
        day = cal.date_to_session(pd.Timestamp(last.date()), direction="previous")
        return cal.session_offset(day, sessions).date().isoformat()
    except Exception:  # beyond the calendar's last session
        return None
