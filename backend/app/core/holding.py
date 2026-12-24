"""What to do with an asset held for months or for years, decided once a month at the last close of the month.

Monthly: buy with two of three lights, sell with none. Long term: broad index funds are kept through every fall; of stocks
and crypto only half is kept while the first two lights are off. Tested on 27 indices, 76 stocks and 6 cryptocurrencies
since 2000; the monthly rule was chosen from several variants, so it is recorded with pretend money (`ID_MONTHLY`,
`ID_LONG`) like the other rules on trial.
"""

from typing import Literal

import pandas as pd

from app.core.combined import last_of

Holding = Literal["daily", "monthly", "long"]
ID_MONTHLY, ID_LONG = "test_monthly", "test_long_term"
NAMES = {ID_MONTHLY: "Monthly round (test)", ID_LONG: "Long-term round (test)"}
LIGHTS = ("higher than 12 months ago", "above the 10-month average", "higher 6 months ago than 12 months ago")
NOT_READY = "Needs a year of prices up to the end of a month."


def year_bars(asset_class: str) -> int:
    return 365 if asset_class == "CRYPTO" else 252


def state(daily: pd.DataFrame, asset_class: str, broad_index: bool, month_over: bool) -> dict:
    """The monthly and long-term advice from the last finished month. `month_over`: the latest bar is the last of its month."""
    close, year = daily["close"], year_bars(asset_class)
    ends = last_of("M", daily.index)
    ends[-1] = month_over
    past = close.shift(year)
    lights = pd.DataFrame({
        0: close > past,
        1: close > close.rolling(year * 10 // 12).mean(),
        2: close.shift(year // 2) > past,
    })[ends & past.notna()]
    month = daily.index[ends][-1].date() if ends.any() else None
    as_of = month.isoformat() if month else None
    ready = not lights.empty and lights.index[-1].date() == month
    on = [bool(x) for x in lights.iloc[-1]] if ready else []

    def result(action: str, count: int, text: str) -> dict:
        return {"action": action, "as_of": as_of, "text": text,
                "lights": [{"on": x, "text": t} for x, t in zip(on[:count], LIGHTS)]}

    def said(count: int, what: str) -> str:
        return f"{sum(on[:count])} of {count} {what} lights were on at the end of {month:%B}."

    if ready:
        monthly = result(("STAY OUT", "WAIT", "BUY / HOLD", "BUY / HOLD")[sum(on)], 3, said(3, "monthly"))
        long = result("BUY / HOLD" if any(on[:2]) else "KEEP HALF", 2, said(2, "long-term"))
    else:
        monthly, long = result("N/A", 0, NOT_READY), result("N/A", 0, NOT_READY)
    if broad_index:
        long = result("BUY / HOLD", 0, "Broad index fund: keeping it through every fall earned the most in the tests.")
    return {"monthly": monthly, "long": long}


def suggested(st: dict, broad_index: bool) -> Holding:
    if broad_index:
        return "long"
    return "monthly" if st["monthly"]["action"] != "N/A" else "daily"
