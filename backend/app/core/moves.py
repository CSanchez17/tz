"""The move of an asset over time and the price that turns it to buy, for each holding time.

The chart shows these instead of the signals of single rules: one rule alone neither buys nor sells. The steps are those of
auto mode: buy at BUY / HOLD, sell at STAY OUT, sell half once at KEEP HALF, nothing in between.
"""

import pandas as pd

from app.core import holding
from app.core.sell_price import month_end_levels
from app.core.strategies import STRATEGIES, action_for, prepare

TREND_BARS = 200  # with fewer days the short-history reading gives the advice, which has no past moves


def _trades(actions: pd.Series, close: pd.Series) -> list[dict]:
    out, last = [], None
    for ts, action in actions.items():
        if action == "BUY / HOLD" and last != "BUY":
            side = "BUY"
        elif action == "STAY OUT" and last in ("BUY", "HALF"):
            side = "SELL"
        elif action == "KEEP HALF" and last == "BUY":
            side = "HALF"
        else:
            continue
        last = side
        out.append({"time": int(ts.timestamp()), "side": side, "price": round(float(close[ts]), 6)})
    return out


def _daily_actions(daily: pd.DataFrame) -> pd.Series:
    """The verdict of every day as it was known at that day's close."""
    df = prepare(daily)
    held, ready = pd.Series(0, index=df.index), pd.Series(0, index=df.index)
    for s in STRATEGIES:
        if len(df) < s.min_bars:
            continue
        p = s.positions(df)
        held += p.held.shift(p.seen_after, fill_value=False).astype(int)
        ready.iloc[s.min_bars - 1:] += 1
    return pd.Series([action_for(h, n) for h, n in zip(held.iloc[TREND_BARS - 1:], ready.iloc[TREND_BARS - 1:])],
                     index=df.index[TREND_BARS - 1:], dtype=object)


def history(daily: pd.DataFrame, asset_class: str, broad_index: bool, month_over: bool, bars: int = 400) -> dict[str, list[dict]]:
    """Closes of the last `bars` days at which each move turned to buy or sell. `month_over` as in `holding.state`."""
    lights = holding.month_lights(daily, asset_class, month_over)
    actions = {
        "daily": _daily_actions(daily),
        "monthly": lights.sum(axis=1).map(holding.monthly_action),
        "long": lights[[0, 1]].any(axis=1).map(holding.long_action),
    }
    if broad_index:
        actions["long"] = actions["long"].iloc[:0]  # always kept
    first = daily.index[-min(bars, len(daily))].timestamp()
    return {k: [t for t in _trades(a, daily["close"]) if t["time"] >= first] for k, a in actions.items()}


def _daily_buy(daily: pd.DataFrame, states: list[dict], verdict: dict) -> float | None:
    if verdict.get("young"):  # below the first-day low a rise only ends the sale
        return verdict["next_buy"]["price"] if verdict["next_buy"] and verdict["action"] != "STAY OUT" else None
    ready = [s for s in states if s["ready"]]
    on = {s["id"] for s in ready if s["in_position"]}
    levels = sorted(s["entry_level"] for s in ready if not s["in_position"] and s["entry_level"])
    sma5 = float(daily["close"].tail(5).mean())
    for i, level in enumerate(levels, 1):
        count = len(on - {"rsi2_meanrev"}) + i + ("rsi2_meanrev" in on and level <= sma5)  # that light goes off in a rise
        if action_for(count, len(ready)) == "BUY / HOLD":
            return level
    return None


def buy_prices(daily: pd.DataFrame, asset_class: str, states: list[dict], verdict: dict, longer: dict,
               ends: list[tuple[str, int]]) -> dict[str, dict | None]:
    """The close above which each move turns to buy, with the first day it can happen (`from`, null: any daily close).
    None: it is buy already, or no price decides it. A pullback can also turn the daily move to buy; that has no fixed price."""
    out: dict[str, dict | None] = {"daily": None, "monthly": None, "long": None}

    def answer(price: float, date: str | None = None) -> dict:
        return {"price": round(price, 6), "from": date}

    if verdict["action"] not in ("N/A", "BUY / HOLD") and (level := _daily_buy(daily, states, verdict)) is not None:
        out["daily"] = answer(level)
    if not ends:
        return out
    close, year = daily["close"], holding.year_bars(asset_class)
    day, days = ends[0]
    if longer["monthly"]["action"] in ("WAIT", "STAY OUT"):
        at = len(close) - 1 + days
        third = close.iloc[at - year // 2] > close.iloc[at - year]  # the light that compares two past prices
        levels = month_end_levels(close, year, days)
        out["monthly"] = answer(min(levels) if third else max(levels), day)
    if longer["long"]["action"] == "KEEP HALF":
        out["long"] = answer(min(month_end_levels(close, year, days)), day)
    return out
