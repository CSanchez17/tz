"""What can be said about a new listing (IPO) before the daily rules have enough history.

The four daily rules need 56 to 253 sessions. Until then the reading relies on what a short history does show:
the first trading day, the range since the listing, the short averages (EMA 10/20, only once that many bars
exist) and closes beyond the high or low since listing. These are the classic "IPO base" checks; unlike the daily
rules they have no backtest behind them, so the verdict says so and the size should stay small.
"""

import pandas as pd

from app.core.indicators import atr, ema

FULL_RULES = 253  # the slowest rule (12-month momentum) is ready after this many sessions
MIN_BARS = 5
MAX_EXTENSION_ATR = 2.0  # same anti-FOMO limit as the playbook: further above the EMA 20 is chasing


def _r(x: float) -> float:
    return round(float(x), 6)


def analyze(daily: pd.DataFrame) -> dict | None:
    n = len(daily)
    if n >= FULL_RULES or n == 0:
        return None
    first = daily.iloc[0]
    close = float(daily["close"].iloc[-1])
    hi_i, lo_i = daily["high"].idxmax(), daily["low"].idxmin()
    hi, lo = float(daily["high"].max()), float(daily["low"].min())
    prior_high = float(daily["high"].iloc[:-1].max()) if n > 1 else hi
    a = float(atr(daily, max(2, min(14, n - 1))).iloc[-1]) if n > 2 else hi - lo
    e10 = ema(daily["close"], 10).iloc[-1] if n >= 10 else None
    e20 = ema(daily["close"], 20).iloc[-1] if n >= 20 else None
    low10 = float(daily["low"].iloc[-10:].min())
    # trend-end level: a close below the EMA 20 once it exists, before that the 10-day low
    exit_level, exit_rule = (float(e20), "EMA 20") if e20 is not None else (low10, "10-day low")
    out = {
        "sessions": n,
        "listed": daily.index[0].date().isoformat(),
        "first_day": {k: _r(first[k]) for k in ("open", "high", "low", "close")},
        "high": _r(hi), "high_date": hi_i.date().isoformat(),
        "low": _r(lo), "low_date": lo_i.date().isoformat(),
        "position_pct": round((close - lo) / (hi - lo) * 100, 1) if hi > lo else None,
        "change_from_first_close_pct": round((close / first["close"] - 1) * 100, 2),
        "ema10": _r(e10) if e10 is not None else None,
        "ema20": _r(e20) if e20 is not None else None,
        "atr": _r(a), "atr_pct": round(a / close * 100, 2),
    }
    out["extension_atr"] = round((close - float(e20)) / a, 1) if e20 is not None and a > 0 else None
    out["verdict"] = _verdict(out, close, prior_high, exit_level, exit_rule, n)
    return out


def _verdict(y: dict, close: float, prior_high: float, exit_level: float, exit_rule: str, n: int) -> dict:
    fd_low = y["first_day"]["low"]
    above10 = y["ema10"] is not None and close > y["ema10"]
    above20 = y["ema20"] is None or close > y["ema20"]
    note = (f"Only {n} sessions since the listing on {y['listed']}: no backtested rule applies yet, so keep any "
            f"position small.")
    next_buy = next_sell = None
    if n < MIN_BARS:
        action, head = "WAIT", "Too new to read"
        detail = f"Listed {y['listed']}. Wait for at least a week of trading before judging it."
    elif close < fd_low:
        action, head = "STAY OUT", "Below its first-day low"
        detail = (f"The close {close:,.2f} is under the first day's low {fd_low:,.2f}: most buyers since the listing are "
                  f"at a loss and tend to sell into rebounds. {note}")
        next_buy = fd_low
    elif close > prior_high and above10:
        ext = y["extension_atr"]
        if ext is not None and ext > MAX_EXTENSION_ATR:
            action, head = "HOLD", "New high since the listing, but stretched"
            detail = (f"The close {close:,.2f} is above every price since {y['listed']} (previous high "
                      f"{prior_high:,.2f}), but {ext:.1f} ATR above its 20-day average {y['ema20']:,.2f}: keep what you "
                      f"own, don't chase it. A pullback toward the 10-day average {y['ema10']:,.2f} is a calmer entry. "
                      f"A close below {exit_level:,.2f} ({exit_rule}) ends the uptrend. {note}")
        else:
            action, head = "BUY / HOLD", "Breaking out to a new high since the listing"
            detail = (f"The close {close:,.2f} is above every price since {y['listed']} (previous high "
                      f"{prior_high:,.2f}). A close below {exit_level:,.2f} ({exit_rule}) would end the uptrend. {note}")
        next_sell = exit_level
    elif above10 and above20:
        action, head = "HOLD", "Uptrend since the listing"
        detail = (f"Above its 10 and 20-day averages but below the high since listing ({y['high']:,.2f}). Adding fits "
                  f"on a close above that high. A close below {exit_level:,.2f} ({exit_rule}) ends the uptrend. {note}")
        next_buy, next_sell = y["high"], exit_level
    else:
        action, head = "WAIT", "No trend since the listing yet"
        detail = (f"Inside its range {y['low']:,.2f} – {y['high']:,.2f}. Wait for a close above {y['high']:,.2f}. {note}")
        next_buy = y["high"]

    def lvl(p: float | None, rule: str) -> dict | None:
        return {"price": _r(p), "change": f"{(p / close - 1) * 100:+.1f}%", "rule": rule} if p else None

    return {
        "action": action,
        "headline": f"New listing: {head[0].lower()}{head[1:]}",
        "detail": detail,
        "today": [],
        "next_buy": lvl(next_buy, "High since listing" if next_buy == y["high"] else "First-day low"),
        "next_sell": lvl(next_sell, exit_rule),
        "scenarios": [],
        "young": True,
    }
