"""The monthly and long-term advice of one asset, with the dates of its exchange."""

import pandas as pd

from app.config import BROAD_INDEX, AssetClass
from app.core import holding, moves, sell_price
from app.services.market_hours import coming_month_ends, month_end, session_after


def rules(symbol: str, asset_class: AssetClass, daily: pd.DataFrame) -> dict:
    """`next_check`: the last trading day of the running month. `first_move`: the date of the first advice of a new asset."""
    last, broad = daily.index[-1], symbol in BROAD_INDEX
    following = session_after(symbol, asset_class, last, 1)
    month_over = following is not None and following[:7] != last.date().isoformat()[:7]
    st = holding.state(daily, asset_class, broad, month_over)
    missing = holding.year_bars(asset_class) + 1 - len(daily)
    first = month_end(symbol, asset_class, session_after(symbol, asset_class, last, max(missing, int(month_over))))
    return {
        **st,
        "suggested": holding.suggested(st, broad),
        "next_check": month_end(symbol, asset_class, following),
        "first_move": first if st["monthly"]["action"] == "N/A" else None,
    }


def sell_prices(symbol: str, asset_class: AssetClass, daily: pd.DataFrame, states: list[dict], verdict: dict, longer: dict) -> dict:
    """At which price each of the three moves turns to sell (`core/sell_price.py`). None: no move yet."""
    ends = coming_month_ends(symbol, asset_class, daily.index[-1])
    after = session_after(symbol, asset_class, pd.Timestamp(ends[0][0], tz="UTC"), 1) if ends else None
    return {
        "daily": sell_price.daily(daily, states, verdict, ends, after),
        **sell_price.longer(daily, asset_class, symbol in BROAD_INDEX, longer, ends),
    }


def buy_prices(symbol: str, asset_class: AssetClass, daily: pd.DataFrame, states: list[dict], verdict: dict, longer: dict) -> dict:
    """At which price each move turns to buy."""
    return moves.buy_prices(daily, asset_class, states, verdict, longer, coming_month_ends(symbol, asset_class, daily.index[-1]))


def past_moves(symbol: str, asset_class: AssetClass, daily: pd.DataFrame, longer: dict) -> dict:
    """The days on which each move turned to buy or sell, for the chart."""
    month_over = longer["monthly"]["as_of"] == daily.index[-1].date().isoformat()
    return moves.history(daily, asset_class, symbol in BROAD_INDEX, month_over)
