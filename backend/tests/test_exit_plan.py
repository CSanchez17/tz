from datetime import date

import numpy as np
import pandas as pd

from app.core.exit_plan import plan


def daily(closes):
    idx = pd.date_range("2026-01-01", periods=len(closes), freq="D", tz="UTC")
    c = pd.Series(closes, index=idx, dtype=float)
    return pd.DataFrame({"open": c, "high": c + 1, "low": c - 1, "close": c, "volume": 1e6})


def test_hold_with_stop_below_entry_and_targets_above():
    p = plan(daily(np.full(60, 100.0)), entry=100.0, opened_at=date(2026, 2, 1))
    assert p["action"] == "HOLD"
    assert p["stop"] < 100 < p["target_1"] < p["target_2"]
    assert round(p["target_1"] - 100, 6) == round(2 * (100 - p["initial_stop"]), 6)


def test_target_one_moves_stop_to_break_even_and_trails():
    closes = np.concatenate([np.full(30, 100.0), np.linspace(100, 130, 30)])
    p = plan(daily(closes), entry=100.0, opened_at=date(2026, 1, 30))
    assert p["reached_target_1"] and p["action"] == "TAKE PROFIT"
    assert p["stop"] >= 100 and p["trailing_stop"] > p["initial_stop"]


def test_close_below_stop_says_sell():
    closes = np.concatenate([np.full(40, 100.0), [99, 97, 94, 90]])
    p = plan(daily(closes), entry=100.0, opened_at=date(2026, 2, 9))
    assert p["action"] == "SELL" and "below the stop" in p["text"]
