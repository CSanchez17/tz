"""Daily bars built from hourly ones, for trading days that no daily source has sent yet.

Compared with the real daily bars over about 127 days (9 symbols, December 2026) the close was off by 0.01 to 0.06 % on
average and 0.9 % at worst: the closing auction is not in the hourly prices. The volume is too low for the same reason.
"""

import math

import pandas as pd

from app.services.market_hours import session_hours

NOT_FOR = {"^VIX"}  # trades outside the exchange hours: its estimated close was off by up to 10 %
WINDOW = 250  # trading days looked back
HOUR = pd.Timedelta(hours=1)
SAME_PRICE = 0.02  # hourly and daily closes before the gap differ by more: one of them is not adjusted for a split


def add(symbol: str, daily: pd.DataFrame, hourly: pd.DataFrame, missing: pd.DatetimeIndex) -> pd.DataFrame:
    """`daily` plus the missing days whose hourly bars are complete."""
    known = daily["close"].set_axis(daily.index.normalize())
    known = known[known.index < missing[-1]].tail(5)
    check = from_hours(symbol, hourly, known.index)["close"]
    if check.empty or ((check / known[check.index] - 1).abs() > SAME_PRICE).any():
        return daily
    days = from_hours(symbol, hourly, missing)
    return pd.concat([daily, days]).sort_index() if len(days) else daily


def from_hours(symbol: str, hourly: pd.DataFrame, days: pd.DatetimeIndex) -> pd.DataFrame:
    rows = {}
    for day in days:
        if (session := session_hours(symbol, day)) is None:
            continue
        start, end = session
        bars = hourly[(hourly.index + HOUR > start) & (hourly.index < end)]
        if len(bars) >= math.ceil((end - start) / HOUR):  # an hour is missing: the high, low or close may be too
            rows[day] = [bars["open"].iloc[0], bars["high"].max(), bars["low"].min(), bars["close"].iloc[-1],
                         bars["volume"].sum()]
    index = pd.DatetimeIndex(list(rows), tz="UTC")
    return pd.DataFrame(list(rows.values()), index=index, columns=["open", "high", "low", "close", "volume"], dtype=float)
