import numpy as np
import pandas as pd

from app.core import young_listing


def daily(closes):
    idx = pd.date_range("2026-11-19", periods=len(closes), freq="B", tz="UTC")
    c = pd.Series(closes, index=idx, dtype=float)
    return pd.DataFrame({"open": c, "high": c + 1, "low": c - 1, "close": c, "volume": 1e6})


def test_long_history_is_not_a_new_listing():
    assert young_listing.analyze(daily(np.linspace(50, 60, 300))) is None


def test_below_first_day_low_stays_out():
    y = young_listing.analyze(daily(np.linspace(100, 70, 15)))
    assert y["verdict"]["action"] == "STAY OUT" and y["verdict"]["young"]
    assert y["ema20"] is None  # not enough bars for an EMA 20


def test_calm_breakout_to_new_high_and_stretched_run():
    calm = young_listing.analyze(daily(np.r_[np.full(20, 100.0), 101.5]))
    assert calm["verdict"]["action"] == "BUY / HOLD"
    stretched = young_listing.analyze(daily(np.r_[np.linspace(100, 110, 20), 140.0]))
    assert stretched["verdict"]["action"] == "HOLD" and "stretched" in stretched["verdict"]["headline"]
