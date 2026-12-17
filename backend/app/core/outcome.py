"""Simulates what happened to a signal on the bars after it. Shared by the backtester and the live outcome tracker."""

from dataclasses import dataclass
from typing import Literal

import pandas as pd

from app.schemas.trade_signal import TradeSignal

Outcome = Literal["OPEN", "NOT_FILLED", "TP1", "SL"]


@dataclass
class Result:
    outcome: Outcome
    r: float | None = None  # profit in multiples of initial risk, after costs
    exit_ts: pd.Timestamp | None = None


def simulate(signal: TradeSignal, after: pd.DataFrame, expiry_bars: int, cost_bps: float = 0.0) -> Result:
    """Limit fill at the middle of the entry zone, then first touch of SL or TP1 (same bar: SL, conservative)."""
    long = signal.action == "LONG"
    entry, stop, tp = signal.entry, signal.stop_loss, signal.take_profit_1
    risk = abs(entry - stop)
    cost_r = entry * cost_bps / 10_000 * 2 / risk  # round trip
    filled = False
    for i, (ts, bar) in enumerate(after.iterrows()):
        if not filled:
            if i >= expiry_bars:
                return Result("NOT_FILLED", None, ts)
            if bar["low"] <= entry <= bar["high"]:
                filled = True
            elif (long and bar["low"] <= stop) or (not long and bar["high"] >= stop):
                return Result("NOT_FILLED", None, ts)  # invalidated before fill
            else:
                continue
        hit_sl = bar["low"] <= stop if long else bar["high"] >= stop
        hit_tp = bar["high"] >= tp if long else bar["low"] <= tp
        if hit_sl:
            return Result("SL", -1.0 - cost_r, ts)
        if hit_tp:
            return Result("TP1", abs(tp - entry) / risk - cost_r, ts)
    return Result("OPEN" if filled else ("NOT_FILLED" if len(after) >= expiry_bars else "OPEN"))


def metrics(rs: list[float]) -> dict:
    if not rs:
        return {"trades": 0, "win_rate": None, "profit_factor": None, "expectancy_r": None, "total_r": 0.0, "max_drawdown_r": 0.0}
    wins = [r for r in rs if r > 0]
    losses = [-r for r in rs if r <= 0]
    equity = pd.Series(rs).cumsum()
    drawdown = (equity.cummax().clip(lower=0) - equity).max()
    return {
        "trades": len(rs),
        "win_rate": round(len(wins) / len(rs), 3),
        "profit_factor": round(sum(wins) / sum(losses), 2) if losses else None,
        "expectancy_r": round(sum(rs) / len(rs), 3),
        "total_r": round(float(equity.iloc[-1]), 2),
        "max_drawdown_r": round(float(drawdown), 2),
    }
