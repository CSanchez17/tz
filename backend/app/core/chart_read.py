"""Chart reading from daily OHLCV, the way an analyst reads a chart, without looking at a picture.

- Swing points: local highs/lows (scipy find_peaks) that stand out by at least 1 ATR.
- Levels: swing points clustered within 0.5 ATR; strength = number of touches. Nearest resistances above and
  supports below the last close.
- Structure: last two swing highs and lows -> higher highs/lows (uptrend), lower highs/lows (downtrend) or mixed.
- Events in the last LOOKBACK days, each judged only with levels known before that day:
  breakout / breakdown (close beyond a level), and liquidity sweeps or false breakouts (the high/low pierces a
  level but the close comes back: a trap for those who bought the breakout or sold the breakdown).
- Divergences: price makes a higher high (lower low) while RSI(14) makes a lower high (higher low).
"""

import numpy as np
import pandas as pd
from scipy.signal import find_peaks

from app.core.indicators import atr, rsi

BARS = 250
LOOKBACK = 60
DISTANCE = 5  # bars between swing points; a swing is confirmed DISTANCE bars after it
SHORT_DISTANCE = 3  # for a short history (new listing), so its few turning points still count
MIN_BARS = 15
MAX_LEVELS = 3


def _swings(df: pd.DataFrame, a: float, d: int = DISTANCE) -> tuple[np.ndarray, np.ndarray]:
    highs, _ = find_peaks(df["high"].to_numpy(), distance=d, prominence=a)
    lows, _ = find_peaks(-df["low"].to_numpy(), distance=d, prominence=a)
    return highs, lows


def _cluster(prices: list[tuple[float, pd.Timestamp]], tol: float) -> list[dict]:
    out: list[dict] = []
    for p, t in sorted(prices):
        if out and p - out[-1]["_max"] <= tol:
            c = out[-1]
            c["_sum"] += p
            c["touches"] += 1
            c["_max"] = p
            c["last"] = max(c["last"], t)
        else:
            out.append({"_sum": p, "_max": p, "touches": 1, "last": t})
    return [{"price": c["_sum"] / c["touches"], "touches": c["touches"], "last_touch": c["last"]} for c in out]


def _levels(df: pd.DataFrame, highs: np.ndarray, lows: np.ndarray, a: float, first_day: bool = False) -> list[dict]:
    pts = [(float(df["high"].iloc[i]), df.index[i]) for i in highs] + [(float(df["low"].iloc[i]), df.index[i]) for i in lows]
    if first_day:
        pts += [(float(df["high"].iloc[0]), df.index[0]), (float(df["low"].iloc[0]), df.index[0])]
    return _cluster(pts, 0.5 * a)


def _structure(df: pd.DataFrame, highs: np.ndarray, lows: np.ndarray) -> str:
    if len(highs) < 2 or len(lows) < 2:
        return "unclear"
    hh = df["high"].iloc[highs[-1]] > df["high"].iloc[highs[-2]]
    hl = df["low"].iloc[lows[-1]] > df["low"].iloc[lows[-2]]
    if hh and hl:
        return "uptrend"
    if not hh and not hl:
        return "downtrend"
    return "range"


def _events(df: pd.DataFrame, a_series: pd.Series, d: int = DISTANCE) -> list[dict]:
    out: list[dict] = []
    last_seen: dict[tuple[str, float], int] = {}  # (side, level) -> bar of the last event on that level
    start = max(d * 4, len(df) - LOOKBACK)
    for i in range(start, len(df)):
        known = df.iloc[: i - d]  # swing points confirmed before bar i
        a = float(a_series.iloc[i - 1])
        highs, lows = _swings(known, a, d)
        if len(highs) == 0 and len(lows) == 0:
            continue
        bar, prev = df.iloc[i], df.iloc[i - 1]
        res = float(known["high"].iloc[highs[-1]]) if len(highs) else None  # last swing high
        sup = float(known["low"].iloc[lows[-1]]) if len(lows) else None  # last swing low
        t = df.index[i]
        if res is not None and i - last_seen.get(("high", res), -99) <= d:
            res = None  # same level tested again within a few days: one event, not one per day
        if sup is not None and i - last_seen.get(("low", sup), -99) <= d:
            sup = None
        n = len(out)
        if res is not None and prev["close"] <= res:
            if bar["close"] > res:
                out.append({"time": t, "kind": "breakout", "level": res, "price": float(bar["close"])})
            elif bar["high"] > res:
                out.append({"time": t, "kind": "sweep_high", "level": res, "price": float(bar["high"])})
        if sup is not None and prev["close"] >= sup:
            if bar["close"] < sup:
                out.append({"time": t, "kind": "breakdown", "level": sup, "price": float(bar["close"])})
            elif bar["low"] < sup:
                out.append({"time": t, "kind": "sweep_low", "level": sup, "price": float(bar["low"])})
        for e in out[n:]:
            last_seen[("high" if e["kind"] in ("breakout", "sweep_high") else "low", e["level"])] = i
    # A breakout that closes back below its level within 3 days was a false breakout (and vice versa).
    for e in out:
        if e["kind"] in ("breakout", "breakdown"):
            after = df[df.index > e["time"]].head(3)["close"]
            failed = (after < e["level"]).any() if e["kind"] == "breakout" else (after > e["level"]).any()
            if failed:
                e["kind"] = "false_breakout" if e["kind"] == "breakout" else "false_breakdown"
    return out


def _divergences(df: pd.DataFrame, r: pd.Series, highs: np.ndarray, lows: np.ndarray) -> list[dict]:
    out = []
    recent = len(df) - LOOKBACK
    if len(highs) >= 2 and highs[-1] >= recent:
        i, j = highs[-2], highs[-1]
        if df["high"].iloc[j] > df["high"].iloc[i] and r.iloc[j] < r.iloc[i]:
            out.append({"time": df.index[j], "kind": "bearish_divergence", "price": float(df["high"].iloc[j]),
                        "rsi": [round(float(r.iloc[i]), 1), round(float(r.iloc[j]), 1)]})
    if len(lows) >= 2 and lows[-1] >= recent:
        i, j = lows[-2], lows[-1]
        if df["low"].iloc[j] < df["low"].iloc[i] and r.iloc[j] > r.iloc[i]:
            out.append({"time": df.index[j], "kind": "bullish_divergence", "price": float(df["low"].iloc[j]),
                        "rsi": [round(float(r.iloc[i]), 1), round(float(r.iloc[j]), 1)]})
    return out


def read(daily: pd.DataFrame) -> dict | None:
    df = daily.tail(BARS)
    if len(df) < MIN_BARS:
        return None
    d = DISTANCE if len(df) >= 80 else SHORT_DISTANCE
    a_series = atr(df, min(20, len(df) // 2))
    a = float(a_series.iloc[-1])
    close = float(df["close"].iloc[-1])
    short = len(df) < 80
    # A new listing has few turning points: count smaller swings (0.5 ATR) and its first day's high and low,
    # the levels IPO traders watch.
    highs, lows = _swings(df, 0.5 * a if short else a, d)
    levels = _levels(df, highs, lows, a, first_day=short and len(daily) == len(df))
    resist = sorted([l for l in levels if l["price"] > close], key=lambda l: l["price"])[:MAX_LEVELS]
    support = sorted([l for l in levels if l["price"] < close], key=lambda l: -l["price"])[:MAX_LEVELS]
    r = rsi(df["close"], 14)
    events = _events(df, a_series, d) + _divergences(df, r, highs, lows)
    events.sort(key=lambda e: e["time"])

    def lvl(l: dict) -> dict:
        return {"price": round(l["price"], 6), "touches": l["touches"], "last_touch": l["last_touch"].isoformat(),
                "distance_pct": round((l["price"] / close - 1) * 100, 2)}

    rng = None
    if resist and support:
        lo, hi = support[0]["price"], resist[0]["price"]
        rng = {"low": round(lo, 6), "high": round(hi, 6), "position_pct": round((close - lo) / (hi - lo) * 100, 1)}
    return {
        "bar_ts": df.index[-1].isoformat(),
        "sessions": len(df),
        "short_history": short,
        "close": close,
        "atr": round(a, 6),
        "rsi14": round(float(r.iloc[-1]), 1),
        "structure": _structure(df, highs, lows),
        "resistances": [lvl(l) for l in resist],
        "supports": [lvl(l) for l in support],
        "range": rng,
        "events": [{**e, "time": e["time"].isoformat(), **({"level": round(e["level"], 6)} if "level" in e else {}),
                    "price": round(e["price"], 6)} for e in events],
    }
