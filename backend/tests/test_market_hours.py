import pandas as pd

from app.config import symbol_info
from app.services.market_hours import calendar_code, regular_hours_only, stock_scan_due


def hourly(start: str, periods: int) -> pd.DataFrame:
    idx = pd.date_range(start, periods=periods, freq="h", tz="UTC")
    return pd.DataFrame({"close": range(periods)}, index=idx)


def test_xetra_symbols_use_the_xetra_session():
    assert calendar_code("EUNL.DE") == "XETR" and calendar_code("SPY") == "XNYS"
    info = symbol_info("SXR8.DE", "ETF")
    assert (info["exchange"], info["currency"]) == ("Xetra", "EUR")
    # Xetra 09:00-17:30 CET = 08:00-16:30 UTC; NYSE would keep none of these morning bars
    kept = regular_hours_only(hourly("2026-12-17 06:00", 12), "EUNL.DE")
    assert kept.index[0].hour == 8 and kept.index[-1].hour == 16
    assert stock_scan_due("EUNL.DE", pd.Timestamp("2026-12-17 09:00Z").to_pydatetime())
    assert not stock_scan_due("SPY", pd.Timestamp("2026-12-17 09:00Z").to_pydatetime())


def test_us_session_keeps_open_aligned_last_bar():
    # yfinance US bars start at :30; the 15:30 ET (20:30 UTC) bar holds the last half hour of the session
    idx = pd.date_range("2026-12-17 14:30", periods=8, freq="h", tz="UTC")
    kept = regular_hours_only(pd.DataFrame({"close": range(8)}, index=idx), "SPY")
    assert [t.strftime("%H:%M") for t in kept.index] == ["14:30", "15:30", "16:30", "17:30", "18:30", "19:30", "20:30"]
