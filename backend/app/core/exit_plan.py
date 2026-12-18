"""Exit plan for an open long position on daily closes: where it is wrong, where to take profit, how to trail.

- Initial stop: entry - 2 x ATR(20) (ATR at the entry day when known).
- Risk R = entry - initial stop. Target 1 = entry + 2R (sell part, move the stop to break-even), target 2 = entry + 3R.
- Trailing stop (chandelier exit): highest close since entry - 3 x ATR(20); it only moves up.
- The active stop is the highest of initial stop, trailing stop and (after target 1) the entry price.
"""

from datetime import date

import pandas as pd

from app.core.indicators import atr

STOP_ATR, TRAIL_ATR, T1_R, T2_R = 2.0, 3.0, 2.0, 3.0
LOOKBACK = 22  # chandelier lookback when the entry date is unknown


def plan(daily: pd.DataFrame, entry: float, opened_at: date | None = None, rule_exit: float | None = None) -> dict:
    a = atr(daily, 20)
    since = daily.iloc[-LOOKBACK:]
    if opened_at is not None:
        after = daily[daily.index.date >= opened_at]
        if len(after):
            since = after
    atr_entry = float(a.loc[since.index[0]]) if pd.notna(a.loc[since.index[0]]) else float(a.iloc[-1])
    atr_now = float(a.iloc[-1])
    close = float(daily["close"].iloc[-1])

    initial = entry - STOP_ATR * atr_entry
    risk = entry - initial
    t1, t2 = entry + T1_R * risk, entry + T2_R * risk
    high = float(since["close"].max())
    trailing = max(initial, high - TRAIL_ATR * atr_now)
    reached_t1 = high >= t1
    stop = max(initial, trailing, entry if reached_t1 else initial)
    r_now = (close - entry) / risk if risk > 0 else 0.0

    if close < stop:
        action, text = "SELL", f"Sell: the close {close:,.2f} is below the stop {stop:,.2f}."
    elif close >= t2:
        action, text = "TAKE PROFIT", (f"Target 2 ({t2:,.2f}) reached: take profit, or keep a small part with the "
                                       f"trailing stop at {stop:,.2f}.")
    elif reached_t1:
        action, text = "TAKE PROFIT", (f"Target 1 ({t1:,.2f}) reached: sell part (e.g. half) and keep the rest with "
                                       f"the stop at {stop:,.2f} (break-even or better).")
    else:
        action, text = "HOLD", f"Hold. Sell if a day closes below {stop:,.2f}; first target {t1:,.2f}."
    if rule_exit is not None and rule_exit > stop and action == "HOLD":
        text += f" The daily rules turn to sell below {rule_exit:,.2f}, which comes first."
    return {
        "atr": round(atr_now, 6),
        "initial_stop": round(initial, 6),
        "trailing_stop": round(trailing, 6),
        "stop": round(stop, 6),
        "target_1": round(t1, 6),
        "target_2": round(t2, 6),
        "rule_exit": rule_exit,
        "r_multiple": round(r_now, 2),
        "reached_target_1": reached_t1,
        "action": action,
        "text": text,
    }
