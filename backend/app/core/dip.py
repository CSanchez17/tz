"""The dip trade, on trial for five US assets: buy a short drop with a limit order, sell at the first close in profit.

It is recorded as pretend trades only: it never counts in the verdict, sends no alert and stays out of the public track
record. Two versions run side by side; they differ in how far the limit is below the close.
"""

import pandas as pd

SYMBOLS = ("AAPL", "MSFT", "NVDA", "SPY", "QQQ")
DEPTHS = {"test_dip_half": 0.5, "test_dip_full": 1.0}  # in average daily ranges (14 days)
NAMES = {"test_dip_half": "Dip trade, half range (test)", "test_dip_full": "Dip trade, full range (test)"}
START = pd.Timestamp("2026-12-24", tz="UTC")  # first signal day: earlier trades would be a backtest, not a record
WINDOW, LOWEST = 750, 0.25  # a drop is weak when it is in the lowest quarter of the last 750 days
MIN_GAIN, MAX_DAYS = 0.002, 5
MIN_BARS = WINDOW + 10
SALE = pd.Timedelta(hours=12)  # a sale is stamped later than a buy, because both can happen on one day


def signals(daily: pd.DataFrame) -> pd.DataFrame:
    """Per bar: whether it gives a signal, and the average daily range that sets the limit for the next day."""
    close, before = daily["close"], daily["close"].shift()

    def weak(move: pd.Series) -> pd.Series:
        return move.rolling(WINDOW).rank(pct=True) <= LOWEST

    spread = pd.concat([daily["high"] - daily["low"], (daily["high"] - before).abs(), (daily["low"] - before).abs()], axis=1)
    return pd.DataFrame({
        "signal": weak(close.pct_change(10)) & weak(close / daily["open"] - 1),
        "range": spread.max(axis=1).rolling(14).mean(),
    })


def replay(daily: pd.DataFrame, depth: float, last: tuple[str, pd.Timestamp, float] | None = None) -> tuple[list[dict], dict]:
    """The trades after `last` (action, time, price of the latest recorded event), and what the rule does next."""
    days, sig, new = daily.index.normalize(), signals(daily), []
    entry = bought = None
    since = START
    if last:
        action, ts, price = last
        if action == "BUY":
            entry, bought = price, int(days.searchsorted(ts.normalize()))
        else:
            since = ts.normalize()
    i = bought if entry is not None else int(days.searchsorted(since)) + 1  # a signal of day i-1 can buy on day i
    while i < len(daily):
        bar = daily.iloc[i]
        if entry is None and sig["signal"].iloc[i - 1] and days[i - 1] >= START:
            limit = float(daily["close"].iloc[i - 1] - depth * sig["range"].iloc[i - 1])
            if bar["low"] <= limit:
                entry, bought = min(float(bar["open"]), limit), i
                new.append({"action": "BUY", "ts": days[i], "price": entry, "text": f"Limit order at {limit:.2f} was filled."})
        if entry is not None:
            won = bar["close"] / entry - 1 > MIN_GAIN
            if won or i - bought + 1 >= MAX_DAYS:
                why = "First close in profit." if won else f"No close in profit within {MAX_DAYS} trading days."
                new.append({"action": "SELL", "ts": days[i] + SALE, "price": float(bar["close"]), "text": why})
                entry = None
        i += 1
    limit = None
    if entry is None and sig["signal"].iloc[-1] and days[-1] >= START:
        limit = round(float(daily["close"].iloc[-1] - depth * sig["range"].iloc[-1]), 2)
    return new, {"entry": None if entry is None else round(entry, 2), "limit": limit,
                 "days_left": None if entry is None else MAX_DAYS - (len(daily) - bought)}


def state(symbol: str, daily: pd.DataFrame) -> str | None:
    """One sentence on what both versions do next, or None when the rule does not apply or has nothing to do."""
    if symbol not in SYMBOLS or len(daily) < MIN_BARS:
        return None
    parts = []
    for sid, label in (("test_dip_half", "half a daily range"), ("test_dip_full", "a full daily range")):
        now = replay(daily, DEPTHS[sid])[1]
        if now["entry"] is not None:
            parts.append(f"would own it since the order at {label} was filled at {now['entry']:.2f}, "
                         f"until the first close above {now['entry'] * (1 + MIN_GAIN):.2f} or for {now['days_left']} more trading days")
        elif now["limit"] is not None:
            parts.append(f"would place a limit order at {now['limit']:.2f} ({label} below the close), for the next session only")
    text = "; ".join(parts)
    return text[0].upper() + text[1:] + "." if text else None
