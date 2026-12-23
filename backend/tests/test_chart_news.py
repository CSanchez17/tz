from datetime import datetime, timedelta, timezone

import pandas as pd
import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.config import settings
from app.db.models import Base
from app.services import chart_news, news_sources, source

NOW = datetime(2026, 12, 23, 12, tzinfo=timezone.utc)


def item(headline, days, site="Yahoo"):
    return {"headline": headline, "source": site, "url": None, "datetime": (NOW - timedelta(days=days)).isoformat()}


@pytest.fixture
def db(monkeypatch):
    monkeypatch.setattr(settings, "data_mode", "live")
    monkeypatch.setattr(chart_news, "_past_filings", lambda s: [])
    monkeypatch.setattr(chart_news, "_results", lambda s: [])
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    with Session(engine) as session:
        yield session


def test_headlines_stay_after_the_source_drops_them(db, monkeypatch):
    monkeypatch.setattr(news_sources, "headlines", lambda *a: [
        item("Apple sued by a rival", 1), item("Apple shares fall 3%", 1), item("Apple opens a shop", 1)])
    titles = lambda own=None: [n["headline"] for n in chart_news.history(db, "AAPL", "STOCK", "Apple", own)]
    assert titles() == ["Apple sued by a rival"]  # not the price report, not the neutral one

    def down(*a):
        raise source.SourceDown("offline")

    monkeypatch.setattr(news_sources, "headlines", down)
    assert titles() == ["Apple sued by a rival"]
    assert titles({"Apple opens a shop": "good", "Apple sued by a rival": "neutral"}) == ["Apple opens a shop"]


def test_feed_headlines_stay_hidden_with_accounts(db, monkeypatch):
    monkeypatch.setattr(news_sources, "headlines", lambda *a: [item("Apple sued by a rival", 1, "BBC")])
    assert len(chart_news.history(db, "AAPL", "STOCK", "Apple", None)) == 1
    monkeypatch.setattr(settings, "auth_mode", "on")
    assert chart_news.history(db, "AAPL", "STOCK", "Apple", None) == []


def test_results_take_the_color_of_the_next_close(monkeypatch):
    index = pd.date_range("2026-12-14", periods=5, tz="UTC")
    monkeypatch.setattr(chart_news, "get_bars", lambda *a: pd.DataFrame({"close": [100, 100, 95, 95.2, 99]}, index=index))
    at = [pd.Timestamp(t, tz="America/New_York") for t in ("2026-12-15 17:00", "2026-12-17 08:00", "2026-12-18 08:00")]
    monkeypatch.setattr(chart_news.background, "results_times", lambda s: at)
    assert [n["tone"]["mark"] for n in chart_news._results("AAA")] == ["bad", "neutral", "good"]


def test_the_same_filing_months_apart_is_two_events():
    assert len(news_sources.merge([[item("AAA reported a cyberattack (8-K)", 1), item("AAA reported a cyberattack (8-K)", 90)]])) == 2


def test_important_news_takes_the_color_of_a_larger_than_normal_move(db, monkeypatch):
    index = pd.date_range("2026-11-25", periods=28, tz="UTC")
    close = [100 + i % 2 for i in range(28)]  # a normal day is about 1%
    close[20:] = [90 + i % 2 for i in range(8)]  # December 15
    monkeypatch.setattr(chart_news, "get_bars", lambda *a: pd.DataFrame({"close": close}, index=index))
    monkeypatch.setattr(news_sources, "headlines", lambda *a: [
        item("Apple CEO resigns", 8), item("Apple names a new CEO", 7.9), item("Apple unveils a new phone", 5), item("Apple launches a watch", 0)])
    news = chart_news.history(db, "AAPL", "STOCK", "Apple", None)
    assert [(n["tone"]["tag"], n["tone"]["mark"]) for n in news] == [
        ("CEO change", "bad"), ("New product", "neutral"), ("New product", "neutral")]
    assert news[0]["reaction"].startswith("First close after it: -")
    assert "reaction" not in news[2]  # no close after it yet
