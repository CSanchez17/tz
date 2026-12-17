"""Indicators on an OHLCV DataFrame with columns open, high, low, close, volume and a DatetimeIndex."""

import numpy as np
import pandas as pd
from scipy.signal import find_peaks


def ema(s: pd.Series, n: int) -> pd.Series:
    return s.ewm(span=n, adjust=False).mean()


def rsi(close: pd.Series, n: int = 14) -> pd.Series:
    delta = close.diff()
    gain = delta.clip(lower=0).ewm(alpha=1 / n, adjust=False).mean()
    loss = (-delta.clip(upper=0)).ewm(alpha=1 / n, adjust=False).mean()
    rs = gain / loss.replace(0, np.nan)
    return (100 - 100 / (1 + rs)).fillna(100.0)


def atr(df: pd.DataFrame, n: int = 14) -> pd.Series:
    prev_close = df["close"].shift()
    tr = pd.concat(
        [df["high"] - df["low"], (df["high"] - prev_close).abs(), (df["low"] - prev_close).abs()], axis=1
    ).max(axis=1)
    return tr.ewm(alpha=1 / n, adjust=False).mean()


def vwap(df: pd.DataFrame) -> pd.Series:
    """Session VWAP, reset each calendar day (index timezone decides the day)."""
    typical = (df["high"] + df["low"] + df["close"]) / 3
    day = df.index.date
    pv = (typical * df["volume"]).groupby(day).cumsum()
    vol = df["volume"].groupby(day).cumsum()
    return pv / vol


def rvol(volume: pd.Series, n: int = 20) -> pd.Series:
    """Volume relative to the mean of the previous n bars."""
    return volume / volume.shift().rolling(n).mean()


def swing_levels(df: pd.DataFrame, distance: int = 5) -> tuple[list[float], list[float]]:
    """Swing highs (resistance) and swing lows (support)."""
    highs, _ = find_peaks(df["high"].to_numpy(), distance=distance)
    lows, _ = find_peaks(-df["low"].to_numpy(), distance=distance)
    return df["high"].iloc[highs].tolist(), df["low"].iloc[lows].tolist()


def add_features(df: pd.DataFrame) -> pd.DataFrame:
    out = df.copy()
    for n in (20, 50, 200):
        out[f"ema{n}"] = ema(out["close"], n)
    out["rsi14"] = rsi(out["close"])
    out["atr14"] = atr(out)
    out["vwap"] = vwap(out)
    out["rvol"] = rvol(out["volume"])
    return out
