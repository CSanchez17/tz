"""Extreme fear, on trial for stocks, funds and indices: buy when the VIX closes above 40, sell when it closes below 25.

It is recorded as pretend trades only: it never counts in the verdict, sends no alert and stays out of the public track record.
"""

import pandas as pd

ID = "test_extreme_fear"
NAME = "Extreme fear (test)"
BUY_ABOVE, SELL_BELOW = 40.0, 25.0
LATE_BARS = 5  # a buy missed while the app was off still counts for this many trading days: it is a rare event


def state(vix_close: pd.Series) -> dict | None:
    """Whether the signal owns after the latest VIX close, and for how many trading days."""
    if vix_close.empty:
        return None
    held, bars = False, 0
    for v in vix_close:
        if not held and v > BUY_ABOVE:
            held, bars = True, 0
        elif held and v < SELL_BELOW:
            held = False
        bars += held
    return {"in_position": held, "bars": bars, "vix": round(float(vix_close.iloc[-1]), 1)}
