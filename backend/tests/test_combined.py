"""The combined signal on trial: the share it owns, what is recorded, and that it stays out of the advice."""

import numpy as np
import pandas as pd
import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session

from app import main, pipeline
from app.config import settings
from app.core import combined, paper
from app.db.models import Base, StrategyAlert

DAYS = 700


def daily(closes):
    c = pd.Series(closes, index=pd.date_range("2024-01-01", periods=len(closes), freq="B", tz="UTC"), dtype=float)
    return pd.DataFrame({"open": c, "high": c * 1.01, "low": c * 0.99, "close": c, "volume": 1e6})


def path(drift, swing=0.005, last_swing=None):
    move = np.where(np.arange(DAYS) % 2, swing, -swing)
    if last_swing:
        move[-30:] = np.where(np.arange(30) % 2, last_swing, -last_swing)
    return daily(100 * np.cumprod(1 + drift + move))


UP, DOWN = path(0.001), path(-0.001)


def test_share_follows_trend_market_and_restlessness():
    assert combined.state(UP, UP)["share"] == 1
    assert combined.state(UP, DOWN)["share"] == 1  # own trends are enough
    assert combined.state(DOWN, UP)["share"] == 1  # so is the market filter
    assert combined.state(DOWN, DOWN)["share"] == 0
    assert combined.state(path(0.001, last_swing=0.02), UP)["share"] in (0.25, 0.5)
    assert combined.state(UP.iloc[:200], UP) is None


def test_the_share_of_a_day_does_not_use_later_days():
    rng = np.random.default_rng(3)
    a, m = (daily(100 * np.cumprod(1 + rng.normal(0, 0.012, DAYS))) for _ in range(2))
    full = combined.shares(a, m)["share"]
    for n in (400, 455, 512, 600):
        # a finished week or month is known only once the next one has a bar, so the latest bar itself may differ
        assert combined.shares(a.iloc[:n], m.iloc[:n])["share"].iloc[:-1].equals(full.iloc[: n - 1])


@pytest.fixture
def db():
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    with Session(engine) as s:
        yield s


def scan(db, monkeypatch, n, share, symbol="SPY"):
    monkeypatch.setattr(pipeline, "get_bars", lambda *a: UP.iloc[:n])
    monkeypatch.setattr(pipeline, "is_current", lambda *a: True)
    monkeypatch.setattr(combined, "state", lambda *a: {"share": share, "text": ""})
    pipeline.record_combined(db, symbol, "ETF")
    return [(a.action, a.share) for a in db.scalars(select(StrategyAlert).order_by(StrategyAlert.bar_ts))]


def test_records_start_size_changes_and_sale(db, monkeypatch):
    assert scan(db, monkeypatch, 600, 0.0) == []
    assert scan(db, monkeypatch, 601, 0.75) == [("BUY", 0.75)]
    assert scan(db, monkeypatch, 602, 0.75) == [("BUY", 0.75)]
    assert scan(db, monkeypatch, 603, 1.0)[1:] == [("SIZE", 1.0)]
    assert scan(db, monkeypatch, 604, 0.0)[2:] == [("SELL", 0.0)]
    assert scan(db, monkeypatch, 605, 0.0)[3:] == []
    assert scan(db, monkeypatch, 606, 0.5)[3:] == [("BUY", 0.5)]


def test_only_broad_index_funds_and_only_the_private_paper_record(db, monkeypatch):
    assert scan(db, monkeypatch, 600, 1.0, "AAPL") == []
    scan(db, monkeypatch, 600, 1.0)
    monkeypatch.setattr(main, "get_bars", lambda *a: UP)
    monkeypatch.setattr(main, "_visible_symbols", lambda uid: None)
    assert [t["strategy_name"] for t in main.paper_record(db)["trades"]] == ["Combined signal (test)"]
    assert main.track_record(db)["trades"] == []
    assert main.list_alerts(50, db, 1) == []


def test_paper_result_counts_the_share(monkeypatch):
    monkeypatch.setattr(settings, "fee_bps", 0)
    monkeypatch.setattr(settings, "slippage_bps", 0)
    row = {"strategy": combined.ID, "symbol": "SPY", "bar_ts": "2026-01-01"}
    alerts = [{**row, "action": "BUY", "price": 100, "share": 0.5}, {**row, "action": "SIZE", "price": 110, "share": 1.0}]
    assert paper.record(alerts, {"SPY": 99}, {})["trades"][0]["return_pct"] == -5.5  # +5% on half, then -10% on all
    done = paper.record([*alerts, {**row, "action": "SELL", "price": 121, "share": 0.0}], {}, {})["trades"][0]
    assert not done["open"] and done["return_pct"] == 15.5
