"""Four well-known fund portfolios and the S&P 500 as pretend money, on trial. Not part of the advice.

Rules with monthly choices look at the last close of a month and trade at the next close, the first of the new month.
Fixed mixes are put back to their shares once a year, in January. Closes must include dividends: bond funds pay out
most of what they earn.
"""

from collections.abc import Callable
from datetime import date

import pandas as pd

START_VALUE = 10_000.0
COST = 0.0006  # of the amount traded, per purchase or sale
FUNDS = {
    "SPY": "US large companies", "IWM": "US small companies", "VEA": "Developed markets outside the US",
    "VWO": "Emerging markets", "VNQ": "US real estate", "DBC": "Commodities", "GLD": "Gold",
    "TLT": "Long US government bonds", "IEF": "Medium US government bonds", "SHY": "Short US government bonds",
    "AGG": "All US bonds", "BIL": "Cash (US treasury bills)", "TIP": "Inflation-linked US bonds",
}
Weights = dict[str, float]


def dual_momentum(month_ends: pd.DataFrame) -> Weights:
    """Antonacci: stocks while the S&P 500 beat cash over 12 months, US or foreign, whichever rose more. Else bonds."""
    year = month_ends.iloc[-1] / month_ends.iloc[-13] - 1
    if year["SPY"] <= year["BIL"]:
        return {"AGG": 1.0}
    return {"SPY" if year["SPY"] >= year["VEA"] else "VEA": 1.0}


def hybrid(month_ends: pd.DataFrame) -> Weights:
    """Keller: the four strongest of eight funds, average of the 1, 3, 6 and 12-month returns. The part of falling ones
    goes to cash or medium bonds, and everything does while inflation-linked bonds fall."""
    last = month_ends.iloc[-1]
    strength = sum(last / month_ends.iloc[-1 - n] - 1 for n in (1, 3, 6, 12)) / 4
    safe = "IEF" if strength["IEF"] > strength["BIL"] else "BIL"
    if strength["TIP"] <= 0:
        return {safe: 1.0}
    out: Weights = {}
    for fund in strength[["SPY", "IWM", "VEA", "VWO", "DBC", "VNQ", "IEF", "TLT"]].nlargest(4).index:
        choice = fund if strength[fund] > 0 else safe
        out[choice] = out.get(choice, 0.0) + 0.25
    return out


# id -> name, rule in plain words, fixed shares or monthly choice
PORTFOLIOS: dict[str, tuple[str, str, Weights | Callable[[pd.DataFrame], Weights]]] = {
    "sp500": ("S&P 500", "Buy it and keep it. The yardstick for the others.", {"SPY": 1.0}),
    "all_weather": ("All Weather (Ray Dalio)", "A fixed mix that is mostly bonds.",
                    {"SPY": 0.30, "TLT": 0.40, "IEF": 0.15, "GLD": 0.075, "DBC": 0.075}),
    "permanent": ("Permanent Portfolio (Harry Browne)", "A quarter each in stocks, long bonds, gold and short bonds.",
                  {"SPY": 0.25, "TLT": 0.25, "GLD": 0.25, "SHY": 0.25}),
    "dual_momentum": ("Dual momentum (Gary Antonacci)",
                      "US or foreign stocks, whichever rose more in 12 months. Bonds when US stocks did worse than cash.",
                      dual_momentum),
    "hybrid": ("Hybrid allocation (Wouter Keller)",
               "The four strongest of eight funds each month. Cash or bonds when the warning sign is on.", hybrid),
}


def _target(portfolio: str, closes: pd.DataFrame, day: pd.Timestamp) -> Weights:
    """What the rule wants to own from the first session of the month of `day` on."""
    rule = PORTFOLIOS[portfolio][2]
    if not callable(rule):
        return dict(rule)
    before = closes[closes.index < day.replace(day=1)]
    month_ends = before.groupby([before.index.year, before.index.month]).tail(1)
    if len(month_ends) < 13:
        raise ValueError("a year of prices is needed")
    return rule(month_ends)


def advance(portfolio: str, closes: pd.DataFrame, since: date, value: float | None = None,
            weights: Weights | None = None) -> list[tuple[date, float, Weights]]:
    """Value and shares at each close after `since`, going on from `value` and `weights` at the close of `since`.
    Without them the portfolio is bought at the first close after `since`."""
    out = []
    for i in range(1, len(closes)):
        day = closes.index[i]
        if day.date() <= since:
            continue
        month_starts = closes.index[i - 1].month != day.month
        if weights is None or value is None:
            weights = _target(portfolio, closes, day)
            value = START_VALUE * (1 - COST)
        else:
            grown = {f: w * float(closes[f].iloc[i] / closes[f].iloc[i - 1]) for f, w in weights.items()}
            total = sum(grown.values())
            value, weights = value * total, {f: w / total for f, w in grown.items()}
            if month_starts and (callable(PORTFOLIOS[portfolio][2]) or day.month == 1):
                target = _target(portfolio, closes, day)
                traded = sum(abs(target.get(f, 0.0) - weights.get(f, 0.0)) for f in {*target, *weights})
                value, weights = value * (1 - COST * traded), target
        out.append((day.date(), value, weights))
    return out
