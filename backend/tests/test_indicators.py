import numpy as np
import pandas as pd

from app.core.indicators import add_features, atr, rsi, swing_levels


def frame(n=300):
    idx = pd.date_range("2026-01-01", periods=n, freq="h", tz="UTC")
    close = pd.Series(100 + np.sin(np.arange(n) / 10) * 5, index=idx)
    return pd.DataFrame(
        {"open": close, "high": close + 1, "low": close - 1, "close": close, "volume": 1000.0}, index=idx
    )


def test_features_present():
    out = add_features(frame())
    for col in ("ema20", "ema50", "ema200", "rsi14", "atr14", "vwap", "rvol"):
        assert col in out


def test_rsi_bounds():
    r = rsi(frame()["close"])
    assert r.between(0, 100).all()


def test_atr_constant_range():
    assert abs(atr(frame()).iloc[-1] - 2.0) < 0.3


def test_rvol_constant_volume():
    assert add_features(frame())["rvol"].iloc[-1] == 1.0


def test_swing_levels_found():
    res, sup = swing_levels(frame())
    assert res and sup
