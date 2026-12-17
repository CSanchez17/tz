"""Deterministic playbook (see docs/playbook.md). Phase 1: filters. Level construction is a TODO."""

from typing import Literal

import pandas as pd

from app.config import settings

Bias = Literal["LONG", "SHORT", "NONE"]


def daily_bias(daily: pd.DataFrame, allow_short: bool = True) -> Bias:
    """1D close vs EMA200 plus last two swing points (HH/HL or LH/LL). Expects add_features() output."""
    last = daily.iloc[-1]
    highs = daily["high"].rolling(10).max().dropna()
    lows = daily["low"].rolling(10).min().dropna()
    if len(highs) < 20:
        return "NONE"
    hh = highs.iloc[-1] > highs.iloc[-11]
    hl = lows.iloc[-1] > lows.iloc[-11]
    if last["close"] > last["ema200"] and hh and hl:
        return "LONG"
    if allow_short and last["close"] < last["ema200"] and not hh and not hl:
        return "SHORT"
    return "NONE"


def entry_filters(intraday: pd.DataFrame) -> list[str]:
    """Return reasons to skip; empty list means the trigger bar passes. Expects add_features() output."""
    reasons: list[str] = []
    trigger = intraday.iloc[-1]
    pullback = intraday.iloc[-4:-1]
    if abs(trigger["close"] - trigger["ema20"]) > settings.max_extension_atr * trigger["atr14"]:
        reasons.append("extended from EMA20 (anti-FOMO)")
    if trigger["rvol"] < settings.trigger_rvol:
        reasons.append(f"trigger RVOL {trigger['rvol']:.2f} < {settings.trigger_rvol}")
    if (pullback["rvol"] >= settings.pullback_rvol).any():
        reasons.append("pullback volume not contracting")
    return reasons


# TODO Phase 1: build_signal(daily, intraday, levels, events) -> TradeSignal
#   - entry zone at nearest value area (EMA20/EMA50/VWAP/swing level)
#   - stop beyond the structural level, TP1/TP2 at next swing levels
#   - event blocks (earnings < 48h, macro < 4h)
