from datetime import datetime, timedelta, timezone

import pandas as pd
import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker

from app.config import settings
from app.db.models import Base, SimAccount, SimTrade
from app.services import simulation as sim

NOON = datetime(2026, 12, 23, 17, 0, tzinfo=timezone.utc)  # Wednesday, New York is open


@pytest.fixture
def market(monkeypatch):
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False})
    Base.metadata.create_all(engine)
    m = type("Market", (), {})()
    m.now, m.price, m.action, m.watch = NOON, 100.0, "BUY / HOLD", {"AAPL": "STOCK"}
    m.daily = pd.DataFrame({"close": [98.0, 99.0]}, index=pd.to_datetime(["2026-12-21", "2026-12-22"], utc=True))
    m.db = sessionmaker(engine)
    monkeypatch.setattr(sim, "SessionLocal", m.db)
    monkeypatch.setattr(settings, "auth_mode", "off")
    monkeypatch.setattr(sim, "_now", lambda: m.now)
    monkeypatch.setattr(sim.auth, "owner_id", lambda: 1)
    monkeypatch.setattr(sim.wl_service, "current", lambda uid: dict(m.watch))
    monkeypatch.setattr(sim.wl_service, "names", lambda uid: {})
    monkeypatch.setattr(sim, "get_bars", lambda *a, **k: m.daily)
    monkeypatch.setattr(sim, "quotes", lambda wl: {
        s: {"last": m.price, "stale": False, "as_of": (m.now - timedelta(minutes=70)).isoformat()} for s in wl})
    monkeypatch.setattr(sim.analysis, "overview", lambda wl: [
        {"symbol": s, "error": None, "stale": False, "verdict": {"action": m.action, "headline": "why"}} for s in wl])
    return m


def overview(m) -> dict:
    with m.db() as db:
        return sim.overview(db)


def test_buys_keeps_and_sells_by_the_advice(market):
    sim.run()
    sim.run()  # nothing new: no second buy
    market.price = 110.0
    for action in ("HOLD", "WAIT"):
        market.action = action
        sim.run()
    out = overview(market)
    assert [t["side"] for t in out["trades"]] == ["BUY"]
    assert out["accounts"][0]["return_pct"] == out["accounts"][0]["hold_return_pct"] == pytest.approx(9.97, abs=0.01)
    market.action = "STAY OUT"
    sim.run()
    market.price = 55.0
    out = overview(market)
    assert (out["closed"], out["won"], out["accounts"][0]["state"]) == (1, 1, "cash")
    assert out["accounts"][0]["value"] == pytest.approx(1000 * 1.1 * 0.9997 / 1.0003, abs=0.01)
    assert out["accounts"][0]["hold_return_pct"] < -44
    market.action = "BUY / HOLD"
    sim.run()  # buys back with all the money of the account
    assert overview(market)["trades"][0]["amount"] == out["accounts"][0]["value"]


@pytest.mark.parametrize("action", ["HOLD", "WAIT", "STAY OUT", "N/A"])
def test_starts_in_cash_without_a_buy_advice(market, action):
    market.action = action
    sim.run()
    out = overview(market)
    assert out["trades"] == [] and out["accounts"][0]["value"] == 1000 and out["accounts"][0]["state"] == "cash"


def test_stocks_wait_for_the_exchange_and_crypto_does_not(market):
    market.watch["BTC/USD"] = "CRYPTO"
    market.now = NOON.replace(hour=11)
    sim.run()
    assert {a["symbol"]: a["state"] for a in overview(market)["accounts"]} == {"AAPL": "waiting", "BTC/USD": "invested"}


def test_an_index_takes_part(market):
    market.watch["^GSPC"] = "INDEX"
    sim.run()
    assert [a["state"] for a in overview(market)["accounts"]] == ["invested", "invested"]


def test_an_old_price_is_not_used(market, monkeypatch):
    """Just after the open the latest hourly close is still the one of the day before."""
    monkeypatch.setattr(sim, "quotes", lambda wl: {
        s: {"last": 100.0, "stale": False, "as_of": (NOON - timedelta(hours=18)).isoformat()} for s in wl})
    sim.run()
    assert overview(market)["accounts"][0]["state"] == "waiting"


def test_a_split_does_not_change_the_result(market):
    sim.run()
    market.daily = market.daily / 4
    market.price = 25.0
    sim.run()
    with market.db() as db:
        account = db.scalar(select(SimAccount))
        assert account.shares * 25 == pytest.approx(1000 / 1.0003) and account.start_price == pytest.approx(25)
    sim.run()
    with market.db() as db:
        assert db.scalar(select(SimAccount)).start_price == pytest.approx(25)  # adjusted once
        assert len(db.scalars(select(SimTrade)).all()) == 1


def test_a_symbol_off_the_watchlist_goes_on(market):
    sim.run()
    market.watch.pop("AAPL")
    market.action = "STAY OUT"
    sim.run()
    assert overview(market)["closed"] == 1


def test_off_for_the_multi_user_edition(market, monkeypatch):
    monkeypatch.setattr(settings, "auth_mode", "on")
    sim.run()
    with market.db() as db:
        assert db.scalars(select(SimAccount)).all() == []
