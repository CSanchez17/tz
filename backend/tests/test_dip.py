"""The dip trade on trial: limit order after a short drop, sold at the first close in profit; private paper record only."""

import numpy as np
import pandas as pd
import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session

from app import main, pipeline
from app.core import dip
from app.db.models import Base, StrategyAlert

SIGNAL = 800  # the bar that gives the signal


def daily(after):
    """A rising market, ten weak days that end in a signal, then the given (open, high, low, close) bars."""
    close = np.r_[100 + 0.1 * np.arange(SIGNAL - 9), 179 - 2.0 * np.arange(1, 11)]
    rows = [(c - 0.1, c + 1, c - 1, c) for c in close[:-10]] + [(c + 1.5, c + 2, c - 1, c) for c in close[-10:]] + after
    index = pd.date_range(end=dip.START + pd.Timedelta(days=len(after)), periods=len(rows), freq="D")
    return pd.DataFrame(rows, index=index, columns=["open", "high", "low", "close"], dtype=float).assign(volume=1e6)


BASE = daily([])
CLOSE = float(BASE["close"].iloc[-1])
LIMIT = CLOSE - 0.5 * float(dip.signals(BASE)["range"].iloc[-1])
FILL_AND_WIN = (CLOSE, CLOSE + 1, LIMIT - 0.1, CLOSE)
FILL = (CLOSE, CLOSE, LIMIT - 0.1, LIMIT - 0.05)
DOWN = (LIMIT - 1, LIMIT - 1, LIMIT - 1, LIMIT - 1)


@pytest.fixture
def db():
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    with Session(engine) as s:
        yield s


def scan(db, monkeypatch, after, symbol="AAPL"):
    monkeypatch.setattr(pipeline, "get_bars", lambda *a: daily(after).set_axis(BASE.index.append(
        pd.date_range(dip.START + pd.Timedelta(days=1), periods=len(after), freq="D"))))
    pipeline.record_dip(db, symbol, "STOCK")
    q = select(StrategyAlert).where(StrategyAlert.strategy == "test_dip_half").order_by(StrategyAlert.bar_ts)
    return [(a.action, round(a.price, 2)) for a in db.scalars(q)]


def test_order_is_shown_after_the_signal_and_only_for_the_five_assets():
    assert dip.signals(BASE)["signal"].iloc[-1]
    assert f"limit order at {LIMIT:.2f}" in dip.state("AAPL", BASE)
    assert dip.state("BTC/USD", BASE) is None and dip.state("AAPL", BASE.tail(700)) is None


def test_buy_and_sale_on_one_day_are_both_recorded_once(db, monkeypatch):
    assert scan(db, monkeypatch, []) == []
    expected = [("BUY", round(LIMIT, 2)), ("SELL", round(CLOSE, 2))]
    assert scan(db, monkeypatch, [FILL_AND_WIN]) == expected
    assert scan(db, monkeypatch, [FILL_AND_WIN]) == expected


def test_no_fill_means_no_trade(db, monkeypatch):
    assert scan(db, monkeypatch, [(CLOSE, CLOSE + 9, LIMIT + 0.1, CLOSE + 9)]) == []


def test_gap_below_the_limit_buys_at_the_open_and_the_fifth_close_ends_the_trade(db, monkeypatch):
    bars = [DOWN] * 5
    assert scan(db, monkeypatch, bars[:1]) == [("BUY", round(LIMIT - 1, 2))]
    assert len(scan(db, monkeypatch, bars[:4])) == 1
    assert scan(db, monkeypatch, bars)[:2] == [("BUY", round(LIMIT - 1, 2)), ("SELL", round(LIMIT - 1, 2))]


def test_days_missed_while_the_app_was_off_give_the_same_record(db, monkeypatch):
    bars = [FILL, DOWN, (LIMIT, LIMIT + 2, LIMIT, LIMIT + 2)]
    assert scan(db, monkeypatch, bars) == [("BUY", round(LIMIT, 2)), ("SELL", round(LIMIT + 2, 2))]


def test_signals_before_the_start_are_not_recorded(db, monkeypatch):
    early = daily([FILL_AND_WIN])
    monkeypatch.setattr(pipeline, "get_bars", lambda *a: early.set_axis(early.index - pd.Timedelta(days=30)))
    pipeline.record_dip(db, "AAPL", "STOCK")
    assert db.scalar(select(StrategyAlert)) is None


def test_only_in_the_private_paper_record(db, monkeypatch):
    scan(db, monkeypatch, [FILL_AND_WIN])
    monkeypatch.setattr(main, "get_bars", lambda *a: BASE)
    monkeypatch.setattr(main, "_visible_symbols", lambda uid: None)
    trades = main.paper_record(db)["trades"]
    assert "Dip trade, half range (test)" in [t["strategy_name"] for t in trades]
    assert next(t for t in trades if t["strategy"] == "test_dip_half")["return_pct"] > 0
    assert main.track_record(db)["trades"] == [] and main.list_alerts(50, db, 1) == []
