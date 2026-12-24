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
    m.longer = {"monthly": "N/A", "long": "N/A"}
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
        {"symbol": s, "error": None, "stale": False, "verdict": {"action": m.action, "headline": "why"},
         "longer": {h: {"action": a, "text": h} for h, a in m.longer.items()}} for s in wl])
    return m


def overview(m) -> dict:
    with m.db() as db:
        return sim.overview(db)


def account(m, holding="daily", symbol="AAPL") -> dict:
    return next(a for a in overview(m)["accounts"] if a["symbol"] == symbol)["results"][holding]


def states(m, holding="daily") -> dict:
    return {a["symbol"]: a["results"][holding]["state"] for a in overview(m)["accounts"]}


def test_buys_keeps_and_sells_by_the_advice(market):
    sim.run()
    sim.run()  # nothing new: no second buy
    market.price = 110.0
    for action in ("HOLD", "WAIT"):
        market.action = action
        sim.run()
    assert [t["side"] for t in overview(market)["trades"]] == ["BUY"]
    assert account(market)["return_pct"] == account(market)["hold_return_pct"] == pytest.approx(9.97, abs=0.01)
    market.action = "STAY OUT"
    sim.run()
    market.price = 55.0
    a = account(market)
    assert a["state"] == "cash" and overview(market)["trades"][0]["result_pct"] == pytest.approx(9.93, abs=0.01)
    assert a["value"] == pytest.approx(1000 * 1.1 * 0.9997 / 1.0003, abs=0.01) and a["hold_return_pct"] < -44
    market.action = "BUY / HOLD"
    sim.run()  # buys back with all the money of the account
    assert overview(market)["trades"][0]["amount"] == a["value"]


def test_each_holding_time_follows_its_own_move(market):
    market.action, market.longer = "WAIT", {"monthly": "BUY / HOLD", "long": "KEEP HALF"}
    sim.run()
    assert [account(market, h)["state"] for h in sim.HOLDINGS] == ["cash", "invested", "cash"]
    market.longer = {"monthly": "STAY OUT", "long": "BUY / HOLD"}
    sim.run()
    assert [account(market, h)["state"] for h in sim.HOLDINGS] == ["cash", "cash", "invested"]
    assert [(t["holding"], t["side"], t["reason"]) for t in overview(market)["trades"]] == [
        ("long", "BUY", "long"), ("monthly", "SELL", "monthly"), ("monthly", "BUY", "monthly")]
    assert [(t["holding"], t["start"]) for t in overview(market)["totals"]] == [(h, 1000) for h in sim.HOLDINGS]


def test_keep_half_sells_half_once_and_buys_it_back(market):
    market.longer["long"] = "BUY / HOLD"
    sim.run()
    market.longer["long"], market.price = "KEEP HALF", 80.0
    sim.run()
    sim.run()  # half is kept from now on
    a = account(market, "long")
    assert a["state"] == "half" and a["value"] == pytest.approx(800, abs=0.5)
    assert overview(market)["trades"][0]["result_pct"] == pytest.approx(-20.05, abs=0.01)
    market.price = 40.0
    assert account(market, "long")["value"] == pytest.approx(600, abs=0.5)
    market.longer["long"] = "BUY / HOLD"
    sim.run()
    a = account(market, "long")
    assert a["state"] == "invested" and a["value"] == pytest.approx(600, abs=0.5)
    assert len([t for t in overview(market)["trades"] if t["holding"] == "long"]) == 3


@pytest.mark.parametrize("action", ["HOLD", "WAIT", "STAY OUT", "N/A"])
def test_starts_in_cash_without_a_buy_advice(market, action):
    market.action = action
    sim.run()
    assert overview(market)["trades"] == [] and account(market)["value"] == 1000 and account(market)["state"] == "cash"


def test_stocks_wait_for_the_exchange_and_crypto_does_not(market):
    market.watch["BTC/USD"] = "CRYPTO"
    market.now = NOON.replace(hour=11)
    sim.run()
    assert states(market) == {"AAPL": "waiting", "BTC/USD": "invested"}


def test_an_index_takes_part(market):
    market.watch["^GSPC"] = "INDEX"
    sim.run()
    assert states(market) == {"AAPL": "invested", "^GSPC": "invested"}


def test_an_old_price_is_not_used(market, monkeypatch):
    """Just after the open the latest hourly close is still the one of the day before."""
    monkeypatch.setattr(sim, "quotes", lambda wl: {
        s: {"last": 100.0, "stale": False, "as_of": (NOON - timedelta(hours=18)).isoformat()} for s in wl})
    sim.run()
    assert account(market)["state"] == "waiting"


def test_a_split_does_not_change_the_result(market):
    sim.run()
    market.daily = market.daily / 4
    market.price = 25.0
    sim.run()
    with market.db() as db:
        account = db.get(SimAccount, ("AAPL", "daily"))
        assert account.shares * 25 == pytest.approx(1000 / 1.0003) and account.start_price == pytest.approx(25)
    sim.run()
    with market.db() as db:
        assert db.get(SimAccount, ("AAPL", "daily")).start_price == pytest.approx(25)  # adjusted once
        assert len(db.scalars(select(SimTrade)).all()) == 1


def test_a_symbol_off_the_watchlist_goes_on(market):
    sim.run()
    market.watch.pop("AAPL")
    market.action = "STAY OUT"
    sim.run()
    assert overview(market)["trades"][0]["side"] == "SELL"


def test_off_for_the_multi_user_edition(market, monkeypatch):
    monkeypatch.setattr(settings, "auth_mode", "on")
    sim.run()
    with market.db() as db:
        assert db.scalars(select(SimAccount)).all() == []
