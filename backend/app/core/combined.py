"""The combined signal, on trial for broad index funds: two trends, a market filter and a smaller share in restless markets.

It is recorded as pretend trades only: it never counts in the verdict, sends no alert and stays out of the public track record.
"""

import numpy as np
import pandas as pd

ID = "test_combined"
NAME = "Combined signal (test)"
MIN_BARS = 274  # 12 months for the trends plus one month end


def _last_of(period: str, index: pd.DatetimeIndex) -> np.ndarray:
    """True on the last bar of each finished week or month; the period of the latest bar may still be running."""
    p = index.tz_localize(None).to_period(period)
    return np.r_[p[1:] != p[:-1], False]


def shares(daily: pd.DataFrame, market: pd.DataFrame) -> pd.DataFrame:
    """Per bar: `share` to own (0, 0.25 ... 1) and its parts. `market` holds the daily bars of the S&P 500 index."""
    close = daily["close"]
    month_end, week_end = _last_of("M", daily.index), _last_of("W", daily.index)

    year, early = close > close.shift(252), close.shift(126) > close.shift(252)  # last 12 months; months 12 to 7
    known = month_end & close.shift(252).notna()
    trend = pd.Series(np.select([known & year & early, known & ~year & ~early], [1.0, 0.0], np.nan), index=daily.index).ffill()

    above = (market["close"] > market["close"].rolling(200).mean()).astype(float)
    above = above.reindex(above.index.union(daily.index)).ffill().reindex(daily.index)

    returns = close.pct_change()
    normal = returns.expanding(252).std().shift(1)
    size = np.ceil((normal / returns.rolling(20).std()).clip(upper=1) * 4) / 4
    size = size.where(week_end).ffill().fillna(1.0)

    held = (trend == 1) | (above == 1)
    return pd.DataFrame({"share": held * size, "trend": trend == 1, "market": above == 1, "size": size})


def state(daily: pd.DataFrame, market: pd.DataFrame) -> dict | None:
    """What the signal would own after the latest close, or None while the history is too short."""
    if len(daily) < MIN_BARS or len(market) < 200:
        return None
    now = shares(daily, market).iloc[-1]
    if not now["share"]:
        text = "Would own nothing: the long-term trend is down and the S&P 500 is below its 200-day average."
    else:
        why = [w for w, on in (("the long-term trend is up", now["trend"]), ("the S&P 500 is above its 200-day average", now["market"])) if on]
        text = f"Would own {now['share']:.0%} of the planned amount: {' and '.join(why)}"
        text += ", but prices swing more than usual." if now["size"] < 1 else "."
    return {"share": float(now["share"]), "text": text}
