"""Monthly and long-term advice: the lights, new assets, month ends, and what is recorded."""

import numpy as np
import pandas as pd
import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session

from app import main, pipeline
from app.core import brief, holding
from app.db.models import Base, StrategyAlert
from app.services import holding as service


def daily(closes, end="2026-11-30", freq="B"):
    c = pd.Series(np.asarray(closes, float), index=pd.date_range(end=end, periods=len(closes), freq=freq, tz="UTC"))
    return pd.DataFrame({"open": c, "high": c, "low": c, "close": c, "volume": 1e6})


# (12 months ago, 6 months ago, the months before the last day, last day)
def path(year_ago, half_ago, since, last):
    return daily([year_ago] * 150 + [half_ago] + [since] * 125 + [last])


@pytest.mark.parametrize("closes,monthly,long", [
    (path(100, 110, 100, 120), "BUY / HOLD", "BUY / HOLD"),  # 3 lights
    (path(100, 90, 100, 120), "BUY / HOLD", "BUY / HOLD"),  # the first two
    (path(100, 110, 100, 90), "WAIT", "KEEP HALF"),  # only the early months
    (path(100, 90, 60, 95), "WAIT", "BUY / HOLD"),  # only above the average
    (path(100, 90, 100, 80), "STAY OUT", "KEEP HALF"),  # none
])
def test_lights_give_the_move(closes, monthly, long):
    st = holding.state(closes, "STOCK", False, True)
    assert (st["monthly"]["action"], st["long"]["action"]) == (monthly, long)
    assert st["monthly"]["as_of"] == "2026-11-30"
    fund = holding.state(closes, "ETF", True, True)
    assert fund["monthly"]["action"] == monthly and fund["long"]["action"] == "BUY / HOLD"


def test_changes_only_at_the_month_end():
    up = path(100, 110, 100, 120)
    later = daily([*up["close"], *[50] * 15], end="2026-12-21")  # a crash in December
    st = holding.state(later, "STOCK", False, False)
    assert st["monthly"]["action"] == "BUY / HOLD" and st["monthly"]["as_of"] == "2026-11-30"
    assert holding.state(up, "STOCK", False, False)["monthly"]["as_of"] == "2026-10-30"


def test_dates_of_the_next_check_and_of_a_new_asset():
    old = service.rules("AAPL", "STOCK", daily(np.linspace(100, 200, 300)))
    assert old["next_check"] == "2026-12-31" and old["first_move"] is None and old["suggested"] == "monthly"
    assert old["monthly"]["as_of"] == "2026-11-30"  # known at the close of the last trading day
    assert service.rules("AAPL", "STOCK", daily(np.linspace(100, 200, 300), "2026-11-27"))["next_check"] == "2026-11-30"
    new = service.rules("NEW", "STOCK", daily(np.linspace(100, 200, 40), "2026-12-15"))
    assert new["monthly"]["action"] == new["long"]["action"] == "N/A" and new["suggested"] == "daily"
    assert new["first_move"] == "2027-10-29"
    assert service.rules("SPY", "ETF", daily(np.linspace(100, 200, 40)))["suggested"] == "long"
    coin = service.rules("BTC/USD", "CRYPTO", daily(np.linspace(100, 200, 300), freq="D"))
    assert coin["monthly"]["action"] == "N/A" and coin["next_check"] == "2026-12-31"  # a crypto year has 365 days


def test_records_both_rules_apart_from_the_advice(monkeypatch):
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    with Session(engine) as db:
        def scan(day, monthly, long):
            monkeypatch.setattr(pipeline, "get_bars", lambda *a: daily([100.0] * 5, day))
            rules = {k: {"action": a, "text": ""} for k, a in (("monthly", monthly), ("long", long))}
            monkeypatch.setattr(service, "rules", lambda *a: rules)
            pipeline.record_holding_rules(db, "AAPL", "STOCK")
            return [(a.strategy, a.action, a.share) for a in db.scalars(select(StrategyAlert).order_by(StrategyAlert.id))]

        assert scan("2026-12-01", "WAIT", "N/A") == []
        assert scan("2026-12-02", "BUY / HOLD", "KEEP HALF") == [("test_monthly", "BUY", 1.0), ("test_long_term", "BUY", 0.5)]
        assert len(scan("2026-12-03", "WAIT", "KEEP HALF")) == 2
        assert scan("2026-12-04", "STAY OUT", "BUY / HOLD")[2:] == [("test_monthly", "SELL", 0.0), ("test_long_term", "SIZE", 1.0)]
        monkeypatch.setattr(main, "get_bars", lambda *a: daily([100.0] * 5))
        monkeypatch.setattr(main, "_visible_symbols", lambda uid: None)
        assert {t["strategy_name"] for t in main.paper_record(db)["trades"]} == set(holding.NAMES.values())
        assert main.track_record(db)["trades"] == [] and main.list_alerts(50, db, 1) == []


def test_spoken_summary_follows_the_holding_time():
    longer = {"monthly": {"action": "BUY / HOLD", "as_of": "2026-11-30", "text": "2 of 3."}}
    st = {"stale": False, "verdict": {"action": "STAY OUT"}, "longer": longer}
    b = brief.brief("Apple", "STOCK", "USD", st, pd.Timestamp("2026-12-24").date(), holding="monthly")
    assert b["sentences"][0] == "Apple, held for months: keep it, or buy if you don't own it."
