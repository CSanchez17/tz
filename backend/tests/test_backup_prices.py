"""Daily bars from the second source when the usual one leaves days out or is down."""

import httpx
import pandas as pd
import pytest

from app.config import settings
from app.services import backup_prices as bp
from app.services import bar_store
from app.services import market_provider as mp
from app.services.source import SourceDown
from test_bar_cache import source  # noqa: F401

DAYS = bp.sessions("SPY", pd.Timestamp("2026-09-01", tz="UTC"), pd.Timestamp("2026-12-17", tz="UTC"))
TODAY = pd.Timestamp("2026-12-18 12:00", tz="UTC")  # the clock of the `source` fixture


def frame(days, close=100.0):
    return pd.DataFrame({"open": close, "high": close + 1, "low": close - 1, "close": close, "volume": 1e3}, index=days)


@pytest.fixture
def backup(source, monkeypatch):  # noqa: F811
    """The usual source lacks the last day; the second one has every day."""
    source.history = frame(DAYS[:-1])
    asked = []
    monkeypatch.setattr(settings, "twelve_data_api_key", "key")
    monkeypatch.setattr(bp, "_twelve_data", lambda *a: asked.append(a) or frame(DAYS[-15:], 100.5))
    monkeypatch.setattr(bp, "missing_days", lambda s, d, n, f=bp.missing_days: f(s, d, n, TODAY))
    return asked


def test_missing_day_is_filled_and_replaced_by_the_usual_source_later(source, backup):  # noqa: F811
    assert mp.get_bars("SPY", "ETF", "1d").index[-1] == DAYS[-1]
    assert mp.get_bars("SPY", "ETF", "1d")["close"].iloc[-1] == 100.5
    assert len(backup) == 1 and mp.is_current("SPY", "1d")
    mp._cache.clear()  # the usual source still lacks the day: it stays, without downloading the whole history
    assert mp.get_bars("SPY", "ETF", "1d").index[-1] == DAYS[-1]
    assert source.calls.count(None) == 1 and len(backup) == 1
    source.history = frame(DAYS)
    mp._cache.clear()
    assert mp.get_bars("SPY", "ETF", "1d")["close"].iloc[-1] == 100.0
    assert bar_store.load("SPY", "1d")["close"].iloc[-1] == 100.0


def test_second_source_serves_while_the_usual_one_is_down(source, backup, monkeypatch):  # noqa: F811
    bar_store.save("SPY", "1d", frame(DAYS[:-3]))

    def down(*a, **k):
        raise ConnectionError("429")

    monkeypatch.setattr(mp, "_fetch_bars", down)
    assert list(mp.get_bars("SPY", "ETF", "1d").index[-3:]) == list(DAYS[-3:])
    assert mp.is_current("SPY", "1d")


def test_prices_that_do_not_match_are_refused(source, backup, monkeypatch):  # noqa: F811
    monkeypatch.setattr(bp, "_twelve_data", lambda *a: frame(DAYS[-15:], 10.0))
    assert mp.get_bars("SPY", "ETF", "1d").index[-1] == DAYS[-2]


def test_asked_only_for_us_listings_with_a_key_and_without_accounts(monkeypatch):
    monkeypatch.setattr(settings, "data_mode", "live")
    monkeypatch.setattr(settings, "twelve_data_api_key", "")
    assert not bp.covers("SPY", "ETF")
    monkeypatch.setattr(settings, "twelve_data_api_key", "key")
    assert bp.covers("SPY", "ETF") and bp.covers("BRK-B", "STOCK")
    assert not bp.covers("EUNL.DE", "ETF") and not bp.covers("BTC/USD", "CRYPTO") and not bp.covers("^GSPC", "INDEX")
    monkeypatch.setattr(settings, "auth_mode", "on")
    assert not bp.covers("SPY", "ETF")


def test_reads_the_answer_and_reports_a_refusal(monkeypatch):
    answer = {"status": "ok", "values": [{"datetime": "2026-12-17", "open": "10", "high": "12", "low": "9.5",
                                          "close": "11.25", "volume": "1000"}]}
    monkeypatch.setattr(httpx, "get", lambda url, **k: httpx.Response(
        200, json=answer, request=httpx.Request("GET", url)))
    assert bp._twelve_data("AAPL", DAYS[-1]).loc[DAYS[-1]].tolist() == [10.0, 12.0, 9.5, 11.25, 1000.0]
    answer.clear()
    answer.update(status="error", code=429, message="limit reached")
    with pytest.raises(SourceDown, match="limit reached"):
        bp._twelve_data("AAPL", DAYS[-1])
