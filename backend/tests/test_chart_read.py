import numpy as np
import pandas as pd

from app.core import chart_commentary, chart_read


def frame(close: np.ndarray) -> pd.DataFrame:
    idx = pd.date_range("2026-01-01", periods=len(close), freq="D", tz="UTC")
    return pd.DataFrame({"open": close, "high": close + 0.5, "low": close - 0.5, "close": close, "volume": 1e6}, index=idx)


def wave(n: int = 200, top: float = 110.0, bottom: float = 90.0) -> np.ndarray:
    t = np.arange(n)
    return (top + bottom) / 2 + (top - bottom) / 2 * np.sin(t / 8)


def test_range_levels_found():
    r = chart_read.read(frame(wave()))
    assert r["resistances"] and r["supports"]
    assert abs(max(l["price"] for l in r["resistances"]) - 110.5) < 1.5
    top = max(l["touches"] for l in r["resistances"] + r["supports"])
    assert top >= 3  # the range edges get touched again and again


def test_breakout_detected():
    c = np.concatenate([wave(200), np.full(3, 108.0), np.array([114.0, 115.0, 116.0])])
    r = chart_read.read(frame(c))
    kinds = [e["kind"] for e in r["events"]]
    assert "breakout" in kinds


def test_false_breakout_detected():
    c = np.concatenate([wave(200), np.full(3, 108.0), np.array([113.0, 108.0, 107.0, 107.0])])
    r = chart_read.read(frame(c))
    assert "false_breakout" in [e["kind"] for e in r["events"]]


def test_sweep_high_detected():
    c = np.concatenate([wave(200), np.full(3, 108.0), np.array([108.0, 107.0])])
    df = frame(c)
    df.iloc[-2, df.columns.get_loc("high")] = 113.0  # wick above the range top, close back inside
    r = chart_read.read(df)
    assert "sweep_high" in [e["kind"] for e in r["events"]]


def test_too_short_history_returns_none():
    assert chart_read.read(frame(wave(10))) is None


def test_new_listing_uses_first_day_levels():
    c = np.concatenate([np.linspace(100, 80, 6), np.linspace(80, 130, 15)])  # IPO sell-off, then a run-up
    r = chart_read.read(frame(c))
    assert r["short_history"] and r["sessions"] == 21
    assert any(abs(l["price"] - 100) < 1 for l in r["supports"])  # first day high and low, clustered
    assert "Historial corto" in " ".join(chart_commentary.commentary("NEW", r))


def test_commentary_is_spanish_and_uses_levels():
    r = chart_read.read(frame(wave()))
    text = " ".join(chart_commentary.commentary("TEST", r))
    assert text.startswith("TEST cierra en")
    assert "Resistencias encima" in text and "Soportes debajo" in text
    assert "Qué vigilar" in text
