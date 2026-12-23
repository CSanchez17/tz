"""Headlines from several sources (services/news_sources.py)."""

import time
from datetime import datetime, timedelta, timezone
from email.utils import format_datetime

import httpx
import pandas as pd
import pytest

from app.services import filings, market_scan, news_provider, news_sources, sec_collector, source

NOW = datetime.now(timezone.utc)
BARS = pd.DataFrame({"close": [1.0]}, index=pd.DatetimeIndex([NOW]))


def item(headline, hours, site="Yahoo"):
    return {"headline": headline, "source": site, "url": f"https://x/{headline}", "datetime": (NOW - timedelta(hours=hours)).isoformat()}


def rss(*items):
    rows = "".join(f"<item><title>{t}</title><link>{link}</link><pubDate>{format_datetime(NOW - timedelta(hours=h))}</pubDate></item>"
                   for t, link, h in items)
    return f"<rss><channel>{rows}</channel></rss>".encode()


@pytest.fixture
def live(monkeypatch):
    """Two feeds, of which the second fails; Yahoo and the SEC answer."""
    source.reset()
    monkeypatch.setattr(news_sources.settings, "data_mode", "live")
    monkeypatch.setattr(news_sources, "_found", {})
    monkeypatch.setattr(news_sources, "_asked", float("-inf"))
    monkeypatch.setattr(news_sources, "FEEDS", {"MarketWatch": ["https://a"], "BBC": ["https://b"]})
    feed = rss(("Apple opens a shop", "https://m/1", 2), ("Pineapple prices rise", "https://m/2", 1),
               ("Apple news of last month", "https://m/3", 800), ("Apple link", "javascript:alert(1)", 1))

    def get(url, **k):
        if url == "https://b":
            raise httpx.ConnectError("down")
        return httpx.Response(200, content=feed, request=httpx.Request("GET", url))

    monkeypatch.setattr(httpx, "get", get)
    monkeypatch.setattr(news_provider, "headlines", lambda s, **k: [item("Apple opens a new shop", 3), item("Apple sued", 5)])
    monkeypatch.setattr(filings, "_texts", {})
    monkeypatch.setattr(sec_collector, "filing_news", lambda s, days: [item("AAPL reported results (8-K)", 4, "SEC filing") | {"items": ["2.02"]}])
    yield monkeypatch
    source.reset()


def test_sources_are_merged_and_a_story_is_shown_once(live):
    found = news_sources.headlines("AAPL", "STOCK", "Apple")
    assert [(n["headline"], n["source"]) for n in found] == [
        ("Apple opens a shop", "MarketWatch"), ("AAPL reported results (8-K)", "SEC filing"), ("Apple sued", "Yahoo")]


def test_other_sources_answer_when_the_usual_one_is_down(live):
    def down(*a, **k):
        raise source.SourceDown("x")

    live.setattr(news_provider, "headlines", down)
    assert len(news_sources.headlines("AAPL", "STOCK", "Apple")) == 2
    live.setattr(market_scan.background, "results_times", lambda *a, **k: [])
    live.setattr(sec_collector, "company_name", lambda s: "Apple Inc.")
    assert market_scan._why("AAPL", (NOW - timedelta(hours=2)).date(), BARS) == "Apple opens a shop"
    live.setattr(news_sources, "_found", {})
    live.setattr(news_sources, "_asked", time.monotonic())
    live.setattr(sec_collector, "filing_news", down)
    assert market_scan._why("AAPL", NOW.date(), BARS) is None  # asked again later
    with pytest.raises(source.SourceDown):
        news_sources.headlines("AAPL", "STOCK", "Apple")


def test_subject_of_a_headline(monkeypatch):
    monkeypatch.setattr(sec_collector, "company_name", lambda s: {"XRX": "Xerox Holdings Corp", "TSLA": "Tesla, Inc."}.get(s))
    assert news_sources.subject("XRX", "STOCK", None) == ["Xerox"]
    assert news_sources.subject("TSLA", "STOCK", "TSLA") == ["Tesla"]
    assert news_sources.subject("ANT", "STOCK", "Anthropic, PBC") == ["Anthropic"]
    assert news_sources.subject("NOPE", "STOCK", None) == []
    assert news_sources.subject("XLE", "ETF", "Energy fund") == []
    assert "Wall Street" in news_sources.subject("SPY", "ETF", "SPDR S&P 500 ETF")


def test_filings_as_headlines(monkeypatch):
    def at(days):
        return (NOW - timedelta(days=days)).strftime("%Y-%m-%dT%H:%M:%S.000Z")

    recent = {"form": ["8-K", "8-K", "4", "10-Q", "8-K"], "items": ["2.02,9.01", "8.01,9.01", "", "", "5.02"],
              "acceptanceDateTime": [at(1), at(2), at(3), at(4), at(90)], "accessionNumber": ["0-1-2"] * 5,
              "primaryDocument": ["a.htm"] * 5}
    monkeypatch.setattr(sec_collector, "_submissions", lambda t: {"cik": 7, "filings": {"recent": recent}})
    news = sec_collector.filing_news("AAPL", 30)
    assert [n["headline"] for n in news] == ["AAPL reported results (8-K)", None, "AAPL published its quarterly report (10-Q)"]
    assert news[1]["items"] == ["8.01"]  # the text says what happened
    monkeypatch.setattr(filings, "_texts", {})
    assert len(filings.news("AAPL", 30)) == 2  # not read yet
    assert news[0]["url"] == "https://www.sec.gov/Archives/edgar/data/7/012/a.htm"


def test_the_company_channel_is_read_and_hidden_with_accounts(live):
    live.setattr(news_sources, "_official", {})
    live.setattr(news_sources, "OFFICIAL", {
        "NVDA": {"site": "NVIDIA (official)", "url": "https://n"}, "MSFT": {"site": "Microsoft (official)", "url": "https://n", "events_only": True}})
    feed = rss(("NVIDIA Board Reinstates Its CEO", "https://n/1", 30 * 24), ("Microsoft unveils a new chip", "https://n/2", 5),
               ("Five concerns about work", "https://n/3", 4), ("NVIDIA years ago", "https://n/4", 9000))
    live.setattr(httpx, "get", lambda url, **k: httpx.Response(200, content=feed, request=httpx.Request("GET", url)))
    found = news_sources.from_official("NVDA", "STOCK", "Nvidia")
    assert [n["headline"] for n in found] == ["Five concerns about work", "Microsoft unveils a new chip", "NVIDIA Board Reinstates Its CEO"]
    assert [n["headline"] for n in news_sources.from_official("MSFT", "STOCK", "Microsoft")] == ["Microsoft unveils a new chip"]
    assert news_sources.from_official("AAPL", "STOCK", "Apple") == []
    live.setattr(news_sources.settings, "auth_mode", "on")
    assert news_sources.from_official("NVDA", "STOCK", "Nvidia") == []


def test_older_headlines_of_the_usual_source_must_name_the_asset(live):
    live.setattr(news_provider, "headlines", lambda s, limit=8, **k: [item(f"Chips {i}", i) for i in range(10)] + [item("Apple sued", 20)])
    news = news_sources._usual("AAPL", "STOCK", "Apple")
    assert len(news) == 9 and news[-1]["headline"] == "Apple sued"
