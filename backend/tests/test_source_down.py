"""What the app serves while a price source hangs or fails, and how it recovers."""

import threading
import time

import pandas as pd
import pytest

from app import scanner
from app.services import analysis, source
from app.services import market_provider as mp
from test_bar_cache import bars
from test_bar_cache import source as fake_source  # noqa: F401


@pytest.fixture
def hanging(fake_source, monkeypatch):  # noqa: F811
    """Saved bars for two symbols, then a source that does not answer until `back` is set."""
    for s in ("NVDA", "AAPL"):
        for tf in ("1h", "1d"):
            mp.get_bars(s, "STOCK", tf)
    mp._cache.clear()  # as after a restart
    back = threading.Event()

    def hang(*a, **k):
        back.wait(20)
        return fake_source(*a, **k)

    monkeypatch.setattr(mp, "_fetch_bars", hang)
    monkeypatch.setattr(source, "RETRY", 0.0)
    yield back
    back.set()


def test_saved_bars_are_served_quickly_and_marked(hanging):
    t = time.monotonic()
    for s in ("NVDA", "AAPL", "NVDA", "AAPL"):
        assert len(mp.get_bars(s, "STOCK", "1d", 1000, wait=0.2)) == 600
    assert time.monotonic() - t < 2
    assert source.is_down("stock") and not mp.is_current("NVDA", "1d")
    assert analysis.strategy_states("NVDA", "STOCK")["stale"] is True
    with pytest.raises(source.SourceDown):  # nothing saved: fail at once instead of hanging
        mp.get_bars("MSFT", "STOCK", "1d")
    assert time.monotonic() - t < 3


def test_a_slow_answer_is_not_logged_as_a_failure(hanging, caplog):
    mp.get_bars("NVDA", "STOCK", "1d", wait=0.1)
    assert "no answer from the stock data source yet, the download goes on" in caplog.text


def test_new_bars_show_once_the_source_is_back(hanging, fake_source):  # noqa: F811
    for s in ("NVDA", "AAPL"):
        mp.get_bars(s, "STOCK", "1d", wait=0.1)
    fake_source.history = pd.concat([fake_source.history, bars("2026-08-24", 1, close=105.0)])
    hanging.set()
    for _ in range(50):
        if not source.is_down("stock"):
            break
        time.sleep(0.05)
    assert mp.get_bars("NVDA", "STOCK", "1d")["close"].iloc[-1] == 105.0
    assert mp.is_current("NVDA", "1d")


def test_no_scan_on_saved_bars(hanging, monkeypatch):
    monkeypatch.setattr(scanner.wl_service, "all_symbols", lambda: {"NVDA": "STOCK", "AAPL": "STOCK"})
    monkeypatch.setattr(scanner, "scan_symbol", lambda *a: pytest.fail("scanned saved bars"))
    monkeypatch.setattr(scanner, "refresh", lambda due: mp.refresh(due, wait=0.1))
    assert scanner.scan() == []
