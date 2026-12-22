"""The rule on trial: recorded as pretend trades, kept out of the advice, the alerts and the public track record."""

import numpy as np
import pandas as pd
import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session

from app import main, pipeline
from app.core.strategies import current_states, deep_fall_state
from app.db.models import Base, StrategyAlert

UP = list(np.linspace(100, 150, 250))
FALL = [150 * 0.97 ** k for k in range(1, 8)]
RISE = [FALL[-1] * 1.03 ** k for k in range(1, 12)]


def daily(closes):
    idx = pd.date_range("2025-01-01", periods=len(closes), freq="D", tz="UTC")
    c = pd.Series(closes, index=idx, dtype=float)
    return pd.DataFrame({"open": c, "high": c * 1.01, "low": c * 0.99, "close": c, "volume": 1e6})


def first_day(closes, start, held):
    """Length of the shortest history, from `start` bars on, whose state is `held`."""
    return next(n for n in range(start, len(closes) + 1) if deep_fall_state(daily(closes[:n]), "STOCK")["in_position"] is held)


ALL = UP + FALL + RISE
BUY_AT = first_day(ALL, 250, True)
SELL_AT = first_day(ALL, BUY_AT, False)


@pytest.fixture
def db():
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    with Session(engine) as s:
        yield s


def scan(db, monkeypatch, n, asset_class="STOCK"):
    monkeypatch.setattr(pipeline, "get_bars", lambda *a: daily(ALL[:n]))
    pipeline.record_test_signal(db, "AAPL", asset_class)
    return [a.action for a in db.scalars(select(StrategyAlert).order_by(StrategyAlert.bar_ts))]


def test_state_and_where_it_applies():
    st = deep_fall_state(daily(ALL[:BUY_AT]), "STOCK")
    assert st["started"] and st["rsi"] < 30 and st["since"] == daily(ALL).index[BUY_AT - 1].isoformat()
    assert not deep_fall_state(daily(ALL[: BUY_AT + 1]), "ETF")["started"]
    assert deep_fall_state(daily(ALL), "CRYPTO") is None and deep_fall_state(daily(ALL), "INDEX") is None
    assert deep_fall_state(daily(ALL[:150]), "STOCK") is None
    assert "test_deep_fall" not in {s["id"] for s in current_states(daily(ALL))}


def test_records_one_buy_and_one_sale(db, monkeypatch):
    assert scan(db, monkeypatch, BUY_AT) == ["BUY"]
    assert scan(db, monkeypatch, BUY_AT) == ["BUY"]  # same bar scanned again
    assert scan(db, monkeypatch, BUY_AT + 1) == ["BUY"]
    assert scan(db, monkeypatch, SELL_AT) == ["BUY", "SELL"]
    assert scan(db, monkeypatch, SELL_AT + 1) == ["BUY", "SELL"]


def test_missed_buy_is_skipped_and_missed_sale_is_recorded_late(db, monkeypatch):
    assert scan(db, monkeypatch, BUY_AT + 1) == []
    assert scan(db, monkeypatch, BUY_AT) == ["BUY"]
    assert scan(db, monkeypatch, SELL_AT + 2) == ["BUY", "SELL"]


def test_only_the_private_paper_record_shows_it(db, monkeypatch):
    scan(db, monkeypatch, BUY_AT)
    monkeypatch.setattr(main, "get_bars", lambda *a: daily(ALL[:BUY_AT]))
    monkeypatch.setattr(main, "_visible_symbols", lambda uid: None)
    assert [t["strategy_name"] for t in main.paper_record(db)["trades"]] == ["Deep fall (test)"]
    assert main.track_record(db)["trades"] == []
    assert main.list_alerts(50, db, 1) == []
