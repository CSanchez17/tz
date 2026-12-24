import pandas as pd
import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.db.models import Base, User
from app.services import auto_trade, practice


@pytest.fixture
def m(monkeypatch):
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False})
    Base.metadata.create_all(engine)
    m = type("Market", (), {})()
    m.price, m.closed = 100.0, set()
    m.watch = {"AAPL": "STOCK", "NVDA": "STOCK", "BTC/USD": "CRYPTO", "SPY": "ETF"}
    m.action = dict.fromkeys(m.watch, "WAIT")
    m.long = {}  # symbol -> action of the Year move, for assets followed by it
    daily = pd.DataFrame({"close": [98.0, 99.0]}, index=pd.to_datetime(["2026-12-21", "2026-12-22"], utc=True))
    db = sessionmaker(engine)
    quotes = lambda wl: {s: {"last": m.price, "stale": False} for s in wl}  # noqa: E731
    monkeypatch.setattr(practice, "quotes", quotes)
    monkeypatch.setattr(practice, "get_bars", lambda *a, **k: daily)
    monkeypatch.setattr(practice, "to_base", lambda x, currency: x)
    monkeypatch.setattr(auto_trade, "quotes", quotes)
    monkeypatch.setattr(auto_trade, "SessionLocal", db)
    monkeypatch.setattr(auto_trade, "tradable", lambda s, ac, q: s not in m.closed)
    monkeypatch.setattr(auto_trade.settings, "auth_mode", "off")
    monkeypatch.setattr(auto_trade.wl_service, "current", lambda uid: dict(m.watch))
    monkeypatch.setattr(auto_trade.wl_service, "holdings", lambda uid: dict.fromkeys(m.long, "long"))
    monkeypatch.setattr(auto_trade.analysis, "overview", lambda wl: [
        {"symbol": s, "error": None, "stale": False, "verdict": {"action": m.action.get(s, "WAIT"), "headline": "rules"},
         "longer": {"long": {"action": m.long.get(s), "text": "lights"}}} for s in wl])
    with db() as session:
        session.add(User(id=1, email="a@example.com", password_hash="!"))
        session.commit()
        m.db = session
        m.switch = lambda on: auto_trade.switch(session, 1, on)
        m.view = lambda: practice.overview(session, 1)
        m.trades = lambda: [(t["symbol"], t["side"], t["amount"]) for t in m.view()["trades"]][::-1]
        yield m


def test_off_until_switched_on_and_buys_an_equal_part_once(m):
    m.action["AAPL"] = "BUY / HOLD"
    auto_trade.run()
    assert m.view()["auto"] is False and m.trades() == []
    m.switch(True)
    auto_trade.run()
    assert m.view()["auto"] is True and m.trades() == [("AAPL", "BUY", 2500)]
    assert m.view()["trades"][0]["reason"] == "Day: rules"
    m.action["AAPL"] = "STAY OUT"
    m.switch(False)
    auto_trade.run()
    assert len(m.trades()) == 1


def test_sells_first_and_uses_the_money_for_the_next_buy(m):
    practice.trade(m.db, 1, "NVDA", "STOCK", "BUY", 10_000, None)
    m.action |= {"AAPL": "BUY / HOLD", "NVDA": "HOLD"}
    m.switch(True)
    assert len(m.trades()) == 1  # no free money: no crumbs, tried again later
    m.action["NVDA"] = "STAY OUT"
    auto_trade.run()
    assert [t[:2] for t in m.trades()] == [("NVDA", "BUY"), ("NVDA", "SELL"), ("AAPL", "BUY")]
    assert m.trades()[2][2] == pytest.approx(2498.5, abs=0.1)


def test_year_sells_half_once_and_fills_up_again(m):
    m.long["AAPL"] = "BUY / HOLD"
    m.action["AAPL"] = "STAY OUT"  # the daily move does not count for an asset followed by Year
    m.switch(True)
    m.long["AAPL"] = "KEEP HALF"
    auto_trade.run()
    auto_trade.run()
    assert [t[1] for t in m.trades()] == ["BUY", "SELL"] and m.view()["holdings"][0]["value"] == pytest.approx(1250, abs=1)
    m.long["AAPL"] = "BUY / HOLD"
    auto_trade.run()
    auto_trade.run()
    assert [t[1] for t in m.trades()] == ["BUY", "SELL", "BUY"]
    assert m.view()["holdings"][0]["value"] == pytest.approx(2500, abs=2)


def test_waits_for_the_exchange_and_sells_assets_off_the_watchlist(m):
    m.action["AAPL"] = "BUY / HOLD"
    m.closed = {"AAPL"}
    m.switch(True)
    assert m.trades() == []
    m.closed = set()
    auto_trade.run()
    del m.watch["AAPL"]
    m.action["AAPL"] = "STAY OUT"
    auto_trade.run()
    assert [t[1] for t in m.trades()] == ["BUY", "SELL"]
