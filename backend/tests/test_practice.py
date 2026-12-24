import pandas as pd
import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.db.models import Base
from app.services import practice


@pytest.fixture
def m(monkeypatch):
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False})
    Base.metadata.create_all(engine)
    m = type("Market", (), {})()
    m.price, m.stale = 100.0, False
    m.daily = pd.DataFrame({"close": [98.0, 99.0]}, index=pd.to_datetime(["2026-12-21", "2026-12-22"], utc=True))
    monkeypatch.setattr(practice, "quotes", lambda wl: {s: {"last": m.price, "stale": m.stale} for s in wl})
    monkeypatch.setattr(practice, "get_bars", lambda *a, **k: m.daily)
    monkeypatch.setattr(practice, "to_base", lambda x, currency: x * 0.8 if currency == "USD" else x)
    with Session(engine) as db:
        m.db = db
        m.buy = lambda amount, user=1, symbol="AAPL", ac="STOCK": practice.trade(db, user, symbol, ac, "BUY", amount, None)
        m.sell = lambda share, user=1: practice.trade(db, user, "AAPL", "STOCK", "SELL", None, share)
        m.view = lambda user=1: practice.overview(db, user)
        yield m


def test_buy_sell_and_results_in_the_base_currency(m):
    m.buy(1000)
    m.price = 200.0
    m.buy(1000)
    out = m.view()
    assert out["cash"] == 10_000 and out["holdings"][0]["cost"] == 2000
    assert out["holdings"][0]["shares"] == pytest.approx((12.5 + 6.25) / 1.0003)  # 1,000 EUR = 1,250 USD
    assert out["total"] == pytest.approx(10_000 + 3000 / 1.0003, abs=0.01)
    m.sell(0.5)
    out = m.view()
    assert out["trades"][0]["result_pct"] == pytest.approx((1.5 * 0.9997 / 1.0003 - 1) * 100, abs=0.01)
    assert out["holdings"][0]["cost"] == 1000
    m.sell(1)
    out = m.view()
    assert out["holdings"] == [] and out["cash"] == out["total"] == pytest.approx(10_000 + 3000 * 0.9997 / 1.0003, abs=0.01)
    m.buy(out["cash"])  # everything again, the rounded amount included
    assert m.view()["cash"] == pytest.approx(0, abs=0.01)


def test_refuses_what_is_not_possible(m):
    for wrong in (lambda: m.buy(12_001), lambda: m.sell(1), lambda: m.buy(None)):
        with pytest.raises(practice.PracticeError):
            wrong()
    m.stale = True
    with pytest.raises(practice.PracticeError) as e:
        m.buy(10)
    assert e.value.status == 503 and m.view()["trades"] == []


def test_an_index_can_be_bought(m):
    m.buy(1000, symbol="^GSPC", ac="INDEX")
    assert m.view()["holdings"][0]["symbol"] == "^GSPC"


def test_accounts_are_separate(m):
    m.buy(1000)
    assert m.view(2)["cash"] == 12_000
    with pytest.raises(practice.PracticeError):
        m.sell(1, user=2)


def test_a_split_keeps_the_value(m):
    m.buy(1000)
    before = m.view()["total"]
    m.daily, m.price = m.daily / 4, 25.0
    assert m.view()["total"] == before
    m.sell(1)
    assert m.view()["holdings"] == []
