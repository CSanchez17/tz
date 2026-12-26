"""At which price the move of an asset turns to sell, for each holding time.

It is the level of the rules behind the move, not a forecast of the best price. Some lights change only at a month end, or
not with the price at all: then the answer has a date (`from`), or a reason instead of a price. Averages move a little until
that day, so prices are approximate; the days until then are assumed to close where the last one did.
"""

import pandas as pd

from app.core.holding import year_bars


def _answer(text: str, price: float | None = None, close: float = 0, date: str | None = None, now: bool = False) -> dict:
    return {
        "price": round(price, 6) if price is not None else None,
        "change_pct": round((price / close - 1) * 100, 1) if price is not None else None,
        "from": date, "now": now, "text": text,
    }


def _day(day: str) -> str:
    d = pd.Timestamp(day)
    return f"{d:%b} {d.day}"


def daily(bars: pd.DataFrame, states: list[dict], verdict: dict, ends: list[tuple[str, int]], after: str | None) -> dict | None:
    """The close that switches off the last light. `ends`: coming month ends with the trading days until then; `after`: the
    trading day after the first of them, when the 12-month light can change."""
    close = float(bars["close"].iloc[-1])
    if verdict["action"] == "N/A":
        return None
    if verdict["action"] == "STAY OUT":
        return _answer("The move is sell already.", now=True)
    if verdict.get("young"):
        return _answer("A daily close below the low of the first trading day turns a new listing to sell.", float(bars["low"].iloc[0]), close)
    on = {s["id"]: s for s in states if s["in_position"]}
    if "rsi2_meanrev" in on:
        return _answer("The pullback light is on. It goes off when the price recovers, so for a few days no fall gives a full sell signal.")
    levels = [s["exit_level"] for s in on.values() if s["exit_level"] is not None]
    if "tsmom_12m" not in on:
        return _answer("A daily close below it switches the last light off.", min(levels), close)
    if not ends:
        return _answer("The 12-month light changes only at a month end.")
    levels.append(float(bars["close"].iloc[len(bars) - 1 + ends[0][1] - 252]))
    return _answer(f"The 12-month light changes only at a month end: the close of {_day(ends[0][0])} decides.", min(levels), close, after)


def month_end_levels(close: pd.Series, year: int, days: int) -> tuple[float, float]:
    """The month-end closes, `days` trading days ahead, above which each of the first two lights is on: the price of 12
    months before, and the 10-month average, which includes that close itself."""
    average = year * 10 // 12
    known = close.iloc[-(average - days):].sum() + (days - 1) * close.iloc[-1]
    return float(close.iloc[len(close) - 1 + days - year]), float(known / (average - 1))


def _month_end_level(close: pd.Series, year: int, days: int) -> float:
    """The month-end close below which both of them are off."""
    return min(month_end_levels(close, year, days))


def longer(bars: pd.DataFrame, asset_class: str, broad_index: bool, state: dict, ends: list[tuple[str, int]]) -> dict:
    """The same for assets held for months (`monthly`) and for years (`long`), decided at a month end."""
    close, year = bars["close"], year_bars(asset_class)
    last = float(close.iloc[-1])

    def monthly() -> dict | None:
        if state["monthly"]["action"] == "N/A":
            return None
        if state["monthly"]["action"] == "STAY OUT":
            return _answer("The move is sell already.", now=True)
        for i, (day, days) in enumerate(ends):
            at = len(close) - 1 + days
            if at - year // 2 >= len(close):
                break
            if close.iloc[at - year // 2] <= close.iloc[at - year]:  # the third light compares two past prices
                text = f"The close of {_day(day)} decides."
                if i:
                    text = f"Until {_day(day)} one light stays on, whatever the price does. The level still moves until then."
                return _answer(text, _month_end_level(close, year, days), last, day)
        return _answer("One light stays on for the next months, whatever the price does.")

    def long() -> dict | None:
        if broad_index:
            return _answer("No sell price: broad index funds are always kept.")
        if state["long"]["action"] == "N/A":
            return None
        if state["long"]["action"] == "KEEP HALF":
            return _answer("The move is to keep only half already. The other half is never sold.", now=True)
        if not ends:
            return _answer("The lights change only at a month end.")
        day, days = ends[0]
        return _answer(f"The close of {_day(day)} decides. Below it you sell half and keep the rest.", _month_end_level(close, year, days), last, day)

    return {"monthly": monthly(), "long": long()}
