"""Simulates what happened to a signal on the bars after it. Shared by the backtester and the live outcome tracker."""

from dataclasses import dataclass
from typing import Literal

import pandas as pd

from app.schemas.trade_signal import TradeSignal

Outcome = Literal["OPEN", "NOT_FILLED", "TP1", "TP2", "SL"]


@dataclass
class Result:
    outcome: Outcome
    r: float | None = None  # profit in multiples of initial risk, after costs
    exit_ts: pd.Timestamp | None = None


def simulate(signal: TradeSignal, after: pd.DataFrame, expiry_bars: int, cost_bps: float = 0.0) -> Result:
    """Limit fill at the middle of the entry zone. Half the position is sold at TP1 and the stop on the other half moves
    to the entry; that half ends at TP2 or back at the entry.

    Outcomes: SL (-1 R), TP1 (half at TP1, half at the entry), TP2 (half at each target). Conservative where one bar
    could have hit both levels: the stop wins, and the second half is only judged from the bar after TP1.
    """
    long = signal.action == "LONG"
    entry, stop, tp1, tp2 = signal.entry, signal.stop_loss, signal.take_profit_1, signal.take_profit_2
    risk = abs(entry - stop)
    cost_r = entry * cost_bps / 10_000 * 2 / risk  # round trip
    half_r = abs(tp1 - entry) / risk / 2  # banked at TP1
    filled, tp1_hit = False, False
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
        if tp1_hit:
            if bar["low"] <= entry if long else bar["high"] >= entry:
                return Result("TP1", half_r - cost_r, ts)
            if bar["high"] >= tp2 if long else bar["low"] <= tp2:
                return Result("TP2", half_r + abs(tp2 - entry) / risk / 2 - cost_r, ts)
            continue
        if bar["low"] <= stop if long else bar["high"] >= stop:
            return Result("SL", -1.0 - cost_r, ts)
        if bar["high"] >= tp1 if long else bar["low"] <= tp1:
            tp1_hit = True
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
