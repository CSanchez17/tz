import numpy as np
import pandas as pd
import pytest

from app.core import pattern_library as library
from app.core import patterns
from app.services import patterns as service


def bars(points: list[tuple[int, float]], wick: float = 0.4) -> pd.DataFrame:
    x, y = zip(*points, strict=True)
    close = np.interp(np.arange(x[-1] + 1), x, y)
    opens = np.r_[close[0], close[:-1]]
    idx = pd.date_range("2026-01-01", periods=len(close), freq="D", tz="UTC")
    return pd.DataFrame({"open": opens, "high": np.maximum(opens, close) + wick,
                         "low": np.minimum(opens, close) - wick, "close": close}, index=idx)


W = [(0, 122), (6, 130), (31, 100), (44, 114), (58, 100.5)]


def the(df: pd.DataFrame, id: str) -> patterns.Find:
    return next(f for f in patterns.find(df) if f.id == id)


@pytest.mark.parametrize("id", library.BY_ID)
def test_every_library_example_is_recognised(id):
    _, f = library.example(id)
    entry = library.BY_ID[id]
    assert f.status == "confirmed"
    assert entry.bias in (0, f.direction)
    assert library.stats(id)["cases"] > 0


def test_library_covers_every_rule():
    found = {f.id for e in library.ENTRIES for f in patterns.find(library.example(e.id)[0])}
    assert found <= set(library.BY_ID)
    assert set(patterns.MIRROR) | set(patterns.MIRROR.values()) <= set(library.BY_ID)


def test_open_w_names_the_deciding_closes():
    f = the(bars([*W, (64, 107)]), "double_bottom")
    assert f.status == "forming"
    assert f.up.at(64) == pytest.approx(114.4) and f.down.at(64) == pytest.approx(99.6)


def test_w_fails_below_its_lows():
    f = the(bars([*W, (62, 106), (72, 92)]), "double_bottom")
    assert (f.status, f.direction, f.target) == ("failed", -1, None)


def test_confirmed_w_reaches_its_target():
    f = the(bars([*W, (90, 135)]), "double_bottom")
    assert f.target == pytest.approx(114.4 + 14.8)
    assert f.result == "target"


def test_later_prices_do_not_change_what_was_known():
    """Patterns decided up to a day are the same whether or not the days after it exist."""
    rng = np.random.default_rng(3)
    close = 100 * np.exp(np.cumsum(rng.normal(0, 0.02, 700)))
    opens = np.r_[close[0], close[:-1]]
    df = pd.DataFrame({"open": opens, "high": np.maximum(opens, close) * 1.004, "low": np.minimum(opens, close) * 0.996,
                       "close": close}, index=pd.date_range("2024-01-01", periods=700, freq="D", tz="UTC"))

    def decided(n: int) -> set:
        return {(f.id, f.start, f.end, f.decided, f.status) for f in patterns.find(df.head(n))
                if f.decided is not None and f.decided < 500}

    assert decided(500) and decided(500) == decided(700)


def test_bars_without_trading_are_harmless():
    df = bars([(0, 50), (80, 50)], wick=0)
    assert all(patterns.is_candle(f) for f in patterns.find(df))
    assert patterns.find(df.head(5)) == []


def test_month_and_year_keep_patterns_of_that_size(monkeypatch):
    slow = bars([(x * 3, p) for x, p in W] + [(200, 110)])
    monkeypatch.setattr(service, "get_bars", lambda *a, **k: slow)
    service._cache.clear()
    out = service.for_symbol("X", "STOCK")["patterns"]
    service._cache.clear()
    assert "double_bottom" in [p["id"] for p in out["1Y"]]
    assert "double_bottom" not in [p["id"] for p in out["1M"]]


def test_patterns_from_saved_prices_are_marked(monkeypatch):
    monkeypatch.setattr(service, "get_bars", lambda *a, **k: bars([*W, (64, 107)]))
    monkeypatch.setattr(service, "is_current", lambda symbol, timeframe: timeframe == "1h")
    service._cache.clear()
    saved = service.for_symbol("X", "CRYPTO")["saved_until"]
    service._cache.clear()
    assert set(saved) == {"1d", "1M", "1Y"}
    assert saved["1d"].startswith("2026-03-06")
