"""Deterministic playbook (docs/PLAYBOOK.md). Same inputs always give the same output, so it is backtestable."""

from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Literal

import pandas as pd

from app.config import AssetClass, settings
from app.core.indicators import swing_levels
from app.schemas.trade_signal import TradeSignal

Bias = Literal["LONG", "SHORT", "NONE"]
Status = Literal["CANDIDATE", "NO_TRADE", "BLOCKED"]


@dataclass
class Evaluation:
    status: Status
    reasons: list[str] = field(default_factory=list)
    signal: TradeSignal | None = None


@dataclass
class EventContext:
    earnings_dates: list[datetime] = field(default_factory=list)
    macro_events: list[datetime] = field(default_factory=list)


def daily_bias(daily: pd.DataFrame, allow_short: bool = True) -> Bias:
    """1D close vs EMA200 plus rising/falling 10-day highs and lows (HH/HL or LH/LL)."""
    highs = daily["high"].rolling(10).max().dropna()
    lows = daily["low"].rolling(10).min().dropna()
    if len(highs) < 20 or "ema200" not in daily or pd.isna(daily["ema200"].iloc[-1]):
        return "NONE"  # e.g. a new listing: the EMA 200 needs 200 daily bars
    last = daily.iloc[-1]
    hh, hl = highs.iloc[-1] > highs.iloc[-11], lows.iloc[-1] > lows.iloc[-11]
    lh, ll = highs.iloc[-1] < highs.iloc[-11], lows.iloc[-1] < lows.iloc[-11]
    if last["close"] > last["ema200"] and hh and hl:
        return "LONG"
    if allow_short and last["close"] < last["ema200"] and lh and ll:
        return "SHORT"
    return "NONE"


def entry_filters(intraday: pd.DataFrame) -> list[str]:
    """Reasons to skip the trigger bar; empty list means it passes."""
    reasons: list[str] = []
    trigger = intraday.iloc[-1]
    pullback = intraday.iloc[-settings.pullback_bars - 1 : -1]
    if abs(trigger["close"] - trigger["ema20"]) > settings.max_extension_atr * trigger["atr14"]:
        reasons.append("price ran too far from its 20-hour average")
    if trigger["rvol"] < settings.trigger_rvol:
        reasons.append(f"too little volume on the last candle: {trigger['rvol']:.2f} times the usual, needs {settings.trigger_rvol}")
    if (pullback["rvol"] >= settings.pullback_rvol).any():
        reasons.append("volume did not calm down during the pullback")
    return reasons


def event_block(asset_class: AssetClass, now: datetime, events: EventContext) -> str | None:
    if asset_class != "CRYPTO":
        for d in events.earnings_dates:
            if 0 <= (d.date() - now.date()).days <= settings.earnings_block_days:
                return f"earnings on {d.date()}"
    for m in events.macro_events:
        if timedelta(0) <= m - now <= timedelta(hours=settings.macro_block_hours):
            return f"macro event at {m:%Y-%m-%d %H:%M} UTC"
    return None


def checklist(asset_class: AssetClass, daily: pd.DataFrame, intraday: pd.DataFrame, events: EventContext) -> list[dict]:
    """Status of each playbook gate on the latest closed bars, for display. build_signal stays the decision."""
    d, t = daily.iloc[-1], intraday.iloc[-1]
    highs, lows = daily["high"].rolling(10).max(), daily["low"].rolling(10).min()
    if len(daily) >= 20:
        hh, hl = highs.iloc[-1] > highs.iloc[-11], lows.iloc[-1] > lows.iloc[-11]
        lh, ll = highs.iloc[-1] < highs.iloc[-11], lows.iloc[-1] < lows.iloc[-11]
    else:  # fewer than two 10-day windows: no structure yet
        hh = hl = lh = ll = False
    bias = daily_bias(daily)
    above = d["close"] > d["ema200"]
    ext = abs(t["close"] - t["ema20"]) / t["atr14"]
    pull_max = float(intraday["rvol"].iloc[-settings.pullback_bars - 1 : -1].max())
    blocked = event_block(asset_class, intraday.index[-1].to_pydatetime(), events)
    no_event = "none ahead" if events.earnings_dates or asset_class != "STOCK" else "no macro release ahead, results date unknown"
    structure = "HH/HL" if hh and hl else "LH/LL" if lh and ll else "mixed"

    label = {"LONG": "bullish", "SHORT": "bearish"}.get(bias, "no clear")
    if pd.isna(d["ema200"]):
        trend = (f"not enough history: {len(daily)} daily bars, the EMA200 needs 200 (see the new-listing reading "
                 f"under the chart)")
    else:
        trend = (f"{label} bias: close {d['close']:.2f} {'above' if above else 'below'} EMA200 {d['ema200']:.2f}, "
                 f"10-day structure {structure}")
    items = [("Daily trend", bias != "NONE", trend)]
    if asset_class == "CRYPTO":
        items.append(("Long-only (crypto spot)", bias != "SHORT", f"daily bias {bias}"))
    items += [
        ("No earnings/macro event", blocked is None, blocked or no_event),
        ("Not extended from EMA20", ext <= settings.max_extension_atr, f"{ext:.1f} ATR (max {settings.max_extension_atr})"),
        ("Trigger volume", t["rvol"] >= settings.trigger_rvol, f"RVOL {t['rvol']:.2f} (min {settings.trigger_rvol})"),
        (
            "Pullback volume contracting",
            pull_max < settings.pullback_rvol,
            f"max RVOL {pull_max:.2f} in last {settings.pullback_bars} bars (must stay below {settings.pullback_rvol})",
        ),
    ]
    return [{"rule": r, "ok": bool(ok), "detail": detail} for r, ok, detail in items]


MIN_DAILY_BARS = 200


def build_signal(
    symbol: str,
    asset_class: AssetClass,
    daily: pd.DataFrame,
    intraday: pd.DataFrame,
    events: EventContext | None = None,
    timeframe: str = "1h",
) -> Evaluation:
    """`daily` and `intraday` must come from add_features() and contain only closed bars."""
    if asset_class == "INDEX":
        return Evaluation("NO_TRADE", ["index: reference only, not directly tradable (use an ETF that tracks it)"])
    if len(daily) < MIN_DAILY_BARS:  # e.g. a recent IPO: the EMA200 bias is meaningless on a few weeks of data
        return Evaluation("NO_TRADE", [f"only {len(daily)} daily bars of history; the daily trend needs {MIN_DAILY_BARS}"])
    bias = daily_bias(daily)
    if bias == "NONE":
        return Evaluation("NO_TRADE", ["no clear daily trend: the 200-day average and the last highs and lows do not agree"])
    if bias == "SHORT" and asset_class == "CRYPTO":
        return Evaluation("NO_TRADE", ["daily trend is down, and crypto is only bought here, never sold short"])

    bar_ts = intraday.index[-1].to_pydatetime()
    blocked = event_block(asset_class, bar_ts, events or EventContext())
    if blocked:
        return Evaluation("BLOCKED", [blocked])

    reasons = entry_filters(intraday)
    if reasons:
        return Evaluation("NO_TRADE", reasons)

    long = bias == "LONG"
    trigger = intraday.iloc[-1]
    atr = float(trigger["atr14"])
    close = float(trigger["close"])
    pullback = intraday.iloc[-settings.pullback_bars - 1 : -1]
    extreme = float(pullback["low"].min() if long else pullback["high"].max())

    recent = intraday.tail(120)
    res, sup = swing_levels(recent.iloc[:-1])
    values = {"EMA20": trigger["ema20"], "EMA50": trigger["ema50"], "VWAP": trigger["vwap"]}
    values |= {f"swing {'low' if long else 'high'} {lvl:.2f}": lvl for lvl in (sup if long else res)}
    touched = {k: float(v) for k, v in values.items() if abs(extreme - v) <= settings.value_touch_atr * atr}
    if not touched:
        return Evaluation("NO_TRADE", ["pullback did not reach a value area (EMA20/EMA50/VWAP/swing level)"])
    level_name, level = min(touched.items(), key=lambda kv: abs(extreme - kv[1]))

    lo, hi = sorted((level, close))
    buffer = settings.stop_buffer_atr * atr
    stop = min(extreme, level) - buffer if long else max(extreme, level) + buffer
    if (long and stop >= lo) or (not long and stop <= hi):
        return Evaluation("NO_TRADE", ["trigger closed beyond the pullback extreme"])

    d_res, d_sup = swing_levels(daily.tail(250))
    d_atr = float(daily["atr14"].iloc[-1])
    if long:
        targets = sorted(x for x in d_res if x > hi)
        fallback = [hi + 2 * d_atr, hi + 4 * d_atr]
    else:
        targets = sorted((x for x in d_sup if x < lo), reverse=True)
        fallback = [lo - 2 * d_atr, lo - 4 * d_atr]
    tp1 = targets[0] if targets else fallback[0]
    tp2 = targets[1] if len(targets) > 1 else tp1 + (tp1 - (lo + hi) / 2)

    entry = (lo + hi) / 2
    rr = abs(tp1 - entry) / abs(entry - stop)
    confidence = 5 + (trigger["rvol"] >= 2) + (rr >= 4) + (len(touched) >= 2) + bool(targets)
    side = "above" if long else "below"
    signal = TradeSignal(
        symbol=symbol,
        asset_class=asset_class,
        timeframe=timeframe,
        bar_ts=bar_ts,
        action=bias,
        when_to_act=(
            f"Enter on a {timeframe} candle close inside {lo:.2f}-{hi:.2f} within {settings.signal_expiry_bars} bars; "
            f"cancel if a candle closes {'below' if long else 'above'} {stop:.2f}."
        ),
        entry_zone=(round(lo, 4), round(hi, 4)),
        stop_loss=round(stop, 4),
        take_profit_1=round(tp1, 4),
        take_profit_2=round(tp2, 4),
        confidence=min(int(confidence), 10),
        theoretical_basis=(
            f"Daily bias {bias}: close {side} EMA200 with {'HH/HL' if long else 'LH/LL'} structure. "
            f"Pullback into {level_name} on contracting volume, trigger RVOL {trigger['rvol']:.2f}. "
            f"Target {'daily swing level' if targets else '2x daily ATR (no structure left)'}."
        ),
        three_reasons_to_fail=[
            f"Daily close back {'below' if long else 'above'} EMA200 ({daily['ema200'].iloc[-1]:.2f}) breaks the bias.",
            f"Stop at {stop:.2f} sits just beyond the pullback {'low' if long else 'high'}; a liquidity sweep can trigger it.",
            f"Price may stall at {tp1:.2f} or at the session VWAP ({trigger['vwap']:.2f}) before TP1.",
        ],
    )
    return Evaluation("CANDIDATE", [], signal)
