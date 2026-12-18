"""Staged buy plan from price structure, recomputed from the data every day instead of fixed price levels.

- Tranche 1 (1/3): now, but only while the close is above the 200-day average and the broad market is not a headwind;
  otherwise wait.
- Tranches 2 and 3 (1/3 each): the next support levels at least 1 ATR below the close, taken from the 55-day low,
  the 200-day average and the 52-week low. Each is a zone of +-0.5 ATR around the level.
- Breakout confirmation: a daily close above the prior 55-day high (same level as the Breakout rule).
- Structural stop: a weekly close below the 52-week low minus 2 ATR (room below the deepest tranche) means the structure is broken. Support levels
  come from the bars before the current week, so a break this week shows instead of moving the levels down with it.
- Size: with `risk_pct` of the capital at risk, the largest position is risk_pct / (distance from the average
  entry to the structural stop).
"""

import pandas as pd

from app.core.indicators import atr

SHARE = 1 / 3
MIN_BARS = 250


def _zone(level: float, a: float) -> dict:
    return {"price": round(level, 6), "low": round(level - 0.5 * a, 6), "high": round(level + 0.5 * a, 6)}


def plan(daily: pd.DataFrame, risk_pct: float = 1.0, market_headwind: bool = False) -> dict | None:
    if len(daily) < MIN_BARS:
        return None
    close = float(daily["close"].iloc[-1])
    a = float(atr(daily, 20).iloc[-1])
    sma200 = float(daily["close"].rolling(200).mean().iloc[-1])
    prior = daily.iloc[:-5]
    low55 = float(prior["low"].iloc[-55:].min())
    low52w = float(prior["low"].iloc[-252:].min())
    high55 = float(daily["high"].iloc[-56:-1].max())
    high52w = float(daily["high"].iloc[-252:].max())

    supports: list[tuple[str, float]] = []
    for name, level in sorted(
        [("55-day low", low55), ("200-day average", sma200), ("52-week low", low52w)], key=lambda x: -x[1]
    ):
        if level < close - a and all(abs(level - s[1]) > a for s in supports):
            supports.append((name, level))
    t2 = supports[0] if supports else ("close - 2 ATR", close - 2 * a)
    t3 = supports[1] if len(supports) > 1 else ("tranche 2 - 2 ATR", t2[1] - 2 * a)

    trend_up = close > sma200
    buy_now = trend_up and not market_headwind
    first_label = ("Now" if buy_now else "When the market regime improves" if trend_up
                   else "After a close above the 200-day average")
    tranches = [
        {"n": 1, "label": first_label, "basis": "last close" if trend_up else "200-day average",
         **_zone(close if trend_up else sma200, a), "share": SHARE, "status": "buy" if buy_now else "wait"},
        {"n": 2, "label": "Pullback", "basis": t2[0], **_zone(t2[1], a), "share": SHARE, "status": "limit"},
        {"n": 3, "label": "Deep correction", "basis": t3[0], **_zone(t3[1], a), "share": SHARE, "status": "limit"},
    ]
    stop = low52w - 2 * a
    weekly = daily["close"].resample("W-FRI").last().dropna()
    weekly_close = float(weekly.iloc[-1])
    broken = weekly_close < stop
    avg_entry = sum(t["price"] for t in tranches) / len(tranches)
    distance_pct = (avg_entry - stop) / avg_entry * 100
    max_position_pct = min(100.0, risk_pct / distance_pct * 100) if distance_pct > 0 else None
    atr_pct = a / close * 100
    volatility = "low" if atr_pct < 1.5 else "normal" if atr_pct < 3 else "high"

    if broken:
        summary = (f"Structure broken: the weekly close {weekly_close:,.2f} is below {stop:,.2f}. Don't buy; "
                   f"sell or reduce what you hold until a new base forms.")
    elif trend_up and market_headwind:
        summary = (f"The broad market is a headwind: hold off on the first tranche. Limit orders near "
                   f"{t2[1]:,.2f} and {t3[1]:,.2f} can wait; buy 1/3 once the regime improves or on a close above "
                   f"{high55:,.2f} (breakout).")
    elif not trend_up:
        summary = (f"Below the 200-day average ({sma200:,.2f}): no first tranche yet. Limit orders for tranches 2 "
                   f"and 3 can wait at the support zones.")
    else:
        summary = (f"Buy in thirds instead of all at once: 1/3 now, 1/3 near {t2[1]:,.2f}, 1/3 near {t3[1]:,.2f}. "
                   f"Add on a close above {high55:,.2f} (breakout).")
    return {
        "close": close,
        "atr": round(a, 6),
        "atr_pct": round(atr_pct, 2),
        "volatility": volatility,
        "sma200": round(sma200, 6),
        "high_52w": round(high52w, 6),
        "drawdown_pct": round((close / high52w - 1) * 100, 2),
        "tranches": tranches,
        "breakout": round(high55, 6),
        "structural_stop": round(stop, 6),
        "weekly_close": round(weekly_close, 6),
        "structure_broken": broken,
        "market_headwind": market_headwind,
        "risk_pct": risk_pct,
        "stop_distance_pct": round(distance_pct, 2),
        "max_position_pct": round(max_position_pct, 1) if max_position_pct is not None else None,
        "summary": summary,
    }
