"""Setups on trial: what the scan finds, how the pretend trades end, and that nothing of it reaches the advice."""

from datetime import date, datetime, timezone

import numpy as np
import pandas as pd
import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker

from app.config import settings
from app.core import setups
from app.db.models import Base, MarketScan, Setup
from app.services import market_scan
from app.services.market_hours import last_session

UNTIL = date(2026, 12, 14)


@pytest.fixture
def sessions(monkeypatch):
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    make = sessionmaker(engine, expire_on_commit=False)
    monkeypatch.setattr(market_scan, "SessionLocal", make)
    monkeypatch.setattr(market_scan, "_why", lambda *a: "Company results.")
    return make


def kinds(found, control=False):
    return {(s["kind"], s["symbol"]) for s in found if s["control"] is control}


def test_finds_each_setup_on_its_day_only():
    panel, _ = market_scan.demo_market(UNTIL)
    found = setups.find(panel, sessions=10)
    assert kinds(found) == {("base", "BASEUP"), ("breakout", "BRKOUT"), ("pivot", "GAPPER")}
    assert len([s for s in found if s["control"]]) == 6  # three random stocks per setup
    assert kinds(setups.find(panel, sessions=1)) == {("base", "BASEUP")}
    pivot = next(s for s in found if s["kind"] == "pivot" and not s["control"])
    assert pivot["gap_pct"] > 10 and pivot["volume"] == pytest.approx(6)


def trade(closes, lows=None, opens=None):
    """25 quiet days at 100 with a 4% range, the setup on the last of them, then `closes`."""
    closes = np.array(closes, dtype=float)
    c = np.r_[np.full(25, 100.0), closes]
    o = np.r_[np.full(25, 100.0), opens if opens is not None else np.r_[100.0, closes][:-1]]
    low = np.minimum(o, c) * np.where(np.arange(len(c)) < 25, 0.98, 0.99)
    if lows is not None:
        low[25:] = lows
    bars = pd.DataFrame({"open": o, "high": np.maximum(o, c) * 1.02, "low": low, "close": c},
                        index=pd.date_range("2026-01-01", periods=len(c), tz="UTC"))
    return setups.replay(bars, "breakout", bars.index[24].date())


def test_no_trade_before_the_next_open():
    assert trade([]) is None


def test_stop_costs_one_risk_and_a_gap_below_it_costs_more():
    r = trade([100, 97.5], lows=[99, 97])  # stop at the low of the setup day: 98
    assert r["closed"] and r["result_r"] == pytest.approx(-1.1, abs=0.01)  # -2% and 0.2% costs on 2% risk
    r = trade([100, 90], lows=[99, 88], opens=[100, 92])
    assert r["closed"] and r["result_pct"] == pytest.approx(-8.2)


def test_profit_is_taken_in_part_and_the_rest_cannot_lose():
    up = [101, 102, 103, 104, 105]
    r = trade(up)
    assert r["part_sold"] and not r["closed"] and r["stop"] == 100
    r = trade(up + [99], opens=[100, 101, 102, 103, 104, 105])
    assert r["closed"] and r["result_pct"] == pytest.approx(0.4 * 5 - 0.2)


def test_rest_is_sold_below_the_average():
    assert not trade([104, 108, 112, 116, 120, 124, 128, 118])["closed"]
    r = trade([104, 108, 112, 116, 120, 124, 128, 110])
    assert r["closed"] and r["result_pct"] == pytest.approx(0.4 * 20 + 0.6 * 10 - 0.2)


def test_scan_records_trades_once_and_updates_them(sessions, monkeypatch):
    monkeypatch.setattr(settings, "data_mode", "demo")
    monkeypatch.setattr(settings, "demo_now", datetime(2026, 12, 15, 15, tzinfo=timezone.utc))
    assert market_scan.run() is True
    assert market_scan.run() is False  # this day is done
    with sessions() as db:
        o = market_scan.overview(db)
        assert [b["symbol"] for b in o["bases"]] == ["BASEUP"]
        by_symbol = {t["symbol"]: t for t in o["trades"]}
        assert by_symbol["BRKOUT"]["part_sold"] and by_symbol["BRKOUT"]["result_r"] > 0
        assert by_symbol["GAPPER"]["closed"] and by_symbol["GAPPER"]["result_r"] < 0
        assert by_symbol["GAPPER"]["note"] == "Company results."
        assert [(r["kind"], r["control"], r["closed"] + r["open"]) for r in o["results"]] == [
            ("breakout", False, 1), ("breakout", True, 3), ("pivot", False, 1), ("pivot", True, 3)]


def test_note_is_asked_again_when_the_news_source_did_not_answer(sessions, monkeypatch):
    monkeypatch.setattr(settings, "data_mode", "demo")
    monkeypatch.setattr(settings, "demo_now", datetime(2026, 12, 8, 15, tzinfo=timezone.utc))
    monkeypatch.setattr(market_scan, "demo_market", lambda until, make=market_scan.demo_market: make(UNTIL))
    monkeypatch.setattr(market_scan, "_why", lambda *a: None)
    assert market_scan.run() is True  # GAPPER gapped on this day

    def note():
        with sessions() as db:
            return db.scalar(select(Setup.note).where(Setup.symbol == "GAPPER"))

    assert note() is None
    monkeypatch.setattr(market_scan, "_why", lambda *a: "Wins a large order")
    assert market_scan.run() is False
    assert note() == "Wins a large order"


def test_note_waits_for_both_sources(monkeypatch):
    bars = pd.DataFrame({"close": [1.0, 2.0]}, index=pd.DatetimeIndex(["2026-12-07", "2026-12-08"], tz="UTC"))
    day = bars.index[-1].date()
    news = [{"headline": "Wins a large order", "datetime": "2026-12-08T12:00:00Z"}]
    monkeypatch.setattr(market_scan.news_provider, "headlines", lambda *a, **k: news)

    def down(*a, **k):
        raise ConnectionError("no answer")

    monkeypatch.setattr(market_scan.background, "results_times", down)
    assert market_scan._why("ABC", day, bars) is None  # not a headline that hides the missing results check
    monkeypatch.setattr(market_scan.background, "results_times", lambda *a, **k: [pd.Timestamp("2026-12-08 07:00", tz="America/New_York")])
    assert market_scan._why("ABC", day, bars) == "Company results. Wins a large order"


def test_delisted_stock_ends_at_its_last_known_result(sessions, monkeypatch):
    panel, names = market_scan.demo_market(UNTIL)
    with sessions() as db:
        db.add(Setup(kind="breakout", control=False, symbol="GONE", name="Gone", day=date(2026, 11, 2), close=10, range_pct=4,
                     spark=[], entry=10, result_r=-0.5, result_pct=-2, last_day=date(2026, 11, 20)))
        market_scan._save(db, panel, names, {}, 1)
        gone = db.scalar(select(Setup).where(Setup.symbol == "GONE"))
        assert gone.closed and gone.result_r == -0.5


def test_incomplete_prices_are_not_scanned(sessions, monkeypatch):
    monkeypatch.setattr(settings, "data_mode", "live")
    monkeypatch.setattr(market_scan, "_stocks", lambda client: {f"S{i}": "x" for i in range(2000)})
    monkeypatch.setattr(market_scan, "_year", lambda client, s: None if int(s[1:]) % 2 else pd.DataFrame())
    assert market_scan.run() is False
    with sessions() as db:
        assert db.scalar(select(MarketScan)) is None


def test_scan_is_off_for_the_multi_user_edition(monkeypatch):
    monkeypatch.setattr(settings, "auth_mode", "on")
    assert not market_scan.enabled() and market_scan.run() is False


def test_last_session_waits_for_final_bars():
    at = lambda s: last_session(datetime.fromisoformat(s))  # noqa: E731
    assert at("2026-12-22T21:30:00+00:00") == date(2026, 12, 21)
    assert at("2026-12-22T21:50:00+00:00") == date(2026, 12, 22)
    assert at("2026-12-26T12:00:00+00:00") == date(2026, 12, 24)  # half day before Christmas


def test_light_and_vertical_rise():
    up = pd.Series(np.arange(1.0, 40))
    assert setups.light(up).iloc[-1] and not setups.light(up[::-1].reset_index(drop=True)).iloc[-1]
    c = np.r_[np.full(40, 100.0), 110, 125, 140, 155]
    bars = pd.DataFrame({"close": c, "volume": 1e6}, index=pd.date_range("2026-10-01", periods=len(c), tz="UTC"))
    assert setups.vertical_rise(bars, "STOCK").startswith("Up 55% in five days")
    assert setups.vertical_rise(bars, "CRYPTO") is None
    assert setups.vertical_rise(bars.iloc[:-1], "STOCK") is None
