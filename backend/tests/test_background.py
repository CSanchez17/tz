"""Background for one asset, the market mood and the two trials that come with them. None of it reaches the advice."""

from datetime import date, datetime, timedelta, timezone

import numpy as np
import pandas as pd
import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session

from app import main, pipeline
from app.core import extreme_fear
from app.db.models import Base, NewsScore, StrategyAlert
from app.services import background, mood, news_provider, news_scores, source

NY = "America/New_York"


@pytest.fixture
def db():
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    with Session(engine) as s:
        yield s


def bars(closes, end="2026-12-18"):
    c = pd.Series(closes, index=pd.date_range(end=end, periods=len(closes), freq="B", tz="UTC"), dtype=float)
    return pd.DataFrame({"open": c, "high": c, "low": c, "close": c, "volume": 1e6})


def quiet(n=200, last=0.0):
    move = np.where(np.arange(n) % 2, 0.005, -0.005)
    move[-1] = last
    return bars(100 * np.cumprod(1 + move))


# --- results days ---------------------------------------------------------------------------------------------------


def test_results_after_the_close_count_for_the_next_session():
    index = bars([1] * 10).index  # Mon Dec 7 to Fri Dec 18
    at = [pd.Timestamp(t, tz=NY) for t in ("2026-12-08 07:00", "2026-12-09 16:05", "2026-12-11 17:00", "2026-12-18 16:30")]
    assert [str(index[i].date()) for i in background.reaction_bars(at, index)] == ["2026-12-08", "2026-12-10", "2026-12-14"]


def test_usual_move_needs_enough_results_days(monkeypatch):
    closes = quiet()["close"]
    days = [closes.index[-k].tz_localize(None).tz_localize(NY) + pd.Timedelta(hours=8) for k in (150, 110, 70, 30)]
    for k, m in zip((150, 110, 70, 30), (0.04, -0.06, 0.02, -0.08)):
        closes.iloc[-k:] *= (1 + m) / (closes.iloc[-k] / closes.iloc[-k - 1])
    monkeypatch.setattr(background, "get_bars", lambda *a: closes.to_frame())
    monkeypatch.setattr(background, "results_times", lambda s: days)
    assert background.usual_move("AAA") == {"average_pct": 5.0, "largest_pct": 8.0, "count": 4}
    monkeypatch.setattr(background, "results_times", lambda s: days[:3])
    assert background.usual_move("AAA") is None
    monkeypatch.setattr(background.events, "earnings_dates", lambda s: [date(2026, 12, 30)])
    assert background.next_results("AAA", date(2026, 12, 18))["text"] == "Prices often jump on such days."
    assert background.next_results("AAA", date(2026, 12, 1)) is None  # too far away


# --- why did it move ------------------------------------------------------------------------------------------------


def move(monkeypatch, asset, market, news=(), results=(), symbol="AAA", asset_class="STOCK"):
    monkeypatch.setattr(background, "get_bars", lambda s, *a: market if s == "^GSPC" else asset)
    monkeypatch.setattr(background, "results_times", lambda s: list(results))
    monkeypatch.setattr(background.news_sources, "headlines", lambda *a: list(news))
    return background.large_move(symbol, asset_class)


def test_large_move_names_market_results_or_headlines(monkeypatch):
    fall, calm = quiet(last=-0.06), quiet(last=0.001)
    assert move(monkeypatch, calm, calm) is None
    assert "S&P 500 -4.0%" in move(monkeypatch, fall, quiet(last=-0.04))["text"]
    assert "moved too" not in move(monkeypatch, fall, quiet(last=0.04))["text"]  # the market went the other way
    m = move(monkeypatch, fall, calm, results=[pd.Timestamp("2026-12-17 16:10", tz=NY)])
    assert m["text"] == "Likely reason: the company had just published results." and m["move_pct"] == -6.0
    news = [{"headline": h, "url": None, "datetime": f"2026-12-{d}T10:00:00Z"}
            for h, d in (("AAA opens a shop", 18), ("AAA sued by a rival", 17), ("AAA beats estimates", "01"))]
    m = move(monkeypatch, fall, calm, news)
    assert [h["headline"] for h in m["headlines"]] == ["AAA sued by a rival", "AAA opens a shop"]
    assert move(monkeypatch, fall, calm)["text"].startswith("No clear reason found")
    assert "whole US market" in move(monkeypatch, fall, fall, symbol="^GSPC", asset_class="INDEX")["text"]


# --- market mood ----------------------------------------------------------------------------------------------------


def test_level_compares_with_the_last_three_years_only():
    days = pd.date_range(end="2026-12-18", periods=2500, freq="D")
    s = pd.Series(np.where(np.arange(2500) % 2, 9.0, 11.0), index=days)
    s.iloc[:1000] = 100  # older than three years: must not count
    for last, expected in ((10, "normal"), (12, "high"), (8, "low")):
        s.iloc[-1] = last
        assert mood.level(s) == expected


def test_one_missing_source_does_not_hide_the_others(monkeypatch):
    def down():
        raise source.SourceDown("x")

    days = pd.date_range(end="2026-12-18", periods=800, freq="D")
    ok = pd.Series(np.arange(800.0), index=days)
    words = {"low": "l", "normal": "n", "high": "h"}
    monkeypatch.setattr(mood, "PARTS", [("news", "News", down, words), ("war", "War", lambda: ok, words)])
    monkeypatch.setattr(mood, "get_bars", lambda *a: bars([17] * 10))
    out = mood.market_mood()
    assert [p["level"] for p in out["parts"]] == [None, "high"] and out["parts"][1]["date"] == "2026-12-18"
    assert out["extreme_fear"]["in_position"] is False


# --- extreme fear on trial ------------------------------------------------------------------------------------------


def test_extreme_fear_buys_above_40_and_sells_below_25():
    states = [extreme_fear.state(pd.Series([20, 40, 41, 30, 25, 24, 39][:n])) for n in range(1, 8)]
    assert [s["in_position"] for s in states] == [False, False, True, True, True, False, False]
    assert [s["bars"] for s in states[2:5]] == [1, 2, 3]


def fear_scan(db, monkeypatch, vix, n=200, symbol="SPY", asset_class="ETF"):
    monkeypatch.setattr(pipeline, "get_bars", lambda s, *a: bars(vix) if s == "^VIX" else quiet().iloc[:n])
    monkeypatch.setattr(pipeline, "is_current", lambda *a: True)
    pipeline.record_extreme_fear(db, symbol, asset_class)
    return [a.action for a in db.scalars(select(StrategyAlert).where(StrategyAlert.symbol == symbol).order_by(StrategyAlert.bar_ts))]


def test_extreme_fear_is_recorded_only_in_the_private_paper_record(db, monkeypatch):
    assert fear_scan(db, monkeypatch, [20, 30, 45], symbol="BTC/USD", asset_class="CRYPTO") == []
    assert fear_scan(db, monkeypatch, [20, 30, 45], symbol="EUNL.DE") == []  # Xetra closed before that VIX close
    assert fear_scan(db, monkeypatch, [45] + [30] * 9, n=199) == []  # started too long ago
    assert fear_scan(db, monkeypatch, [20, 45, 30, 30], n=199) == ["BUY"]
    assert fear_scan(db, monkeypatch, [20, 45, 30, 30], n=200) == ["BUY"]
    monkeypatch.setattr(main, "get_bars", lambda *a: quiet())
    monkeypatch.setattr(main, "_visible_symbols", lambda uid: None)
    assert [t["strategy_name"] for t in main.paper_record(db)["trades"]] == ["Extreme fear (test)"]
    assert main.track_record(db)["trades"] == [] and main.list_alerts(50, db, 1) == []
    assert fear_scan(db, monkeypatch, [45, 30, 24]) == ["BUY", "SELL"]


def test_old_vix_prices_record_nothing(db, monkeypatch):
    monkeypatch.setattr(pipeline, "get_bars", lambda s, *a: bars([20, 45]) if s == "^VIX" else quiet())
    monkeypatch.setattr(pipeline, "is_current", lambda *a: False)
    pipeline.record_extreme_fear(db, "SPY", "ETF")
    assert db.scalar(select(StrategyAlert)) is None


# --- news score on trial --------------------------------------------------------------------------------------------


def test_news_score_is_saved_once_a_day_from_fresh_headlines(db, monkeypatch):
    now = datetime.now(timezone.utc)
    news = [{"headline": h, "datetime": (now - timedelta(hours=t)).isoformat()}
            for h, t in (("AAPL sued by a rival", 1), ("AAPL opens a shop", 2), ("AAPL beats estimates", 30))]
    monkeypatch.setattr(news_provider, "headlines", lambda s, fresh: news)
    news_scores.record(db, "AAPL", "STOCK")
    news_scores.record(db, "AAPL", "STOCK")
    row = db.scalars(select(NewsScore)).one()
    assert (row.score, row.warnings, row.good, len(row.headlines)) == (-0.5, 1, 0, 2)
    assert news_scores.progress(db)["days"] == 1


def test_an_old_copy_of_the_headlines_is_not_scored(monkeypatch):
    def down(*a, **k):
        raise source.SourceDown("x")

    monkeypatch.setitem(news_provider._news_cache, ("AAPL", 8), (float("-inf"), [{"headline": "old"}]))
    monkeypatch.setattr(news_provider.settings, "data_mode", "live")
    monkeypatch.setattr(source, "call", down)
    assert news_provider.headlines("AAPL") == [{"headline": "old"}]
    with pytest.raises(source.SourceDown):
        news_provider.headlines("AAPL", fresh=True)
