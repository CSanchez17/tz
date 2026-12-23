"""Coming events of one asset: share releases, crypto expiries, estimated dates and the size over results."""

from datetime import date, datetime, timedelta, timezone
from types import SimpleNamespace

import pandas as pd
import pytest

from app.services import background, events, market_provider


real_earnings_dates = events.earnings_dates


@pytest.fixture(autouse=True)
def no_sources(monkeypatch):
    monkeypatch.setattr(events, "earnings_dates", lambda s: [])
    monkeypatch.setattr(background, "results_times", lambda s: [])
    monkeypatch.setattr(background, "usual_move", lambda s: None)
    monkeypatch.setattr(events, "_announced", set())


def releases(symbol, start="2026-12-23", end="2027-12-31"):
    found = events.share_releases({symbol: "STOCK"}, date.fromisoformat(start), date.fromisoformat(end))
    return [(e["date"], e["confirmed"]) for e in found]


def test_fixed_share_releases_from_the_prospectus():
    assert releases("ANT") == [(d, True) for d in ("2027-01-05", "2027-01-19", "2027-02-02", "2027-05-17", "2027-11-18")]
    assert releases("SPCX") == [(d, True) for d in ("2027-03-18", "2027-05-17", "2027-06-14")]
    assert releases("AAPL") == []


def test_share_releases_follow_the_results(monkeypatch):
    monkeypatch.setattr(events, "earnings_dates", lambda s: [date(2027, 2, 9)])  # a Tuesday
    assert ("2027-02-11", False) in releases("SPCX")
    assert ("2027-02-11", False) in releases("ANT") and ("2027-02-22", False) in releases("ANT")
    # Once published, the real date counts, although the source already gives the next quarter.
    monkeypatch.setattr(events, "earnings_dates", lambda s: [date(2027, 5, 4)])
    monkeypatch.setattr(background, "results_times", lambda s: [pd.Timestamp("2027-02-11 16:05", tz="America/New_York")])
    found = releases("ANT")
    assert ("2027-02-16", True) in found  # Friday, then Tuesday: Monday is a holiday
    assert ("2027-05-06", False) in found and ("2027-05-17", True) not in found  # sooner than the latest date


def test_events_of_one_asset():
    span = date(2026, 12, 23), date(2027, 2, 1)
    btc = [(e["date"], e["kind"]) for e in events.for_symbol("BTC/USD", "CRYPTO", *span)]
    assert ("2026-12-25", "crypto_expiry") in btc and ("2027-01-29", "crypto_expiry") in btc
    assert ("2027-01-27", "fed") in btc and not any(k == "holiday" for _, k in btc)
    ant = events.for_symbol("ANT", "STOCK", *span)
    assert [e["date"] for e in ant] == sorted(e["date"] for e in ant)
    assert {"share_release", "holiday", "cpi", "jobs", "fed"} == {e["kind"] for e in ant}


def test_estimated_results_date_and_size(monkeypatch):
    monkeypatch.setattr(events, "earnings_dates", lambda s: [date(2027, 1, 27)])
    monkeypatch.setattr(background, "usual_move", lambda s: {"average_pct": 5.0, "largest_pct": 9.0, "count": 8})
    e = events.earnings({"MSFT": "STOCK"}, date(2027, 1, 20), date(2027, 1, 30))[0]
    assert not e["confirmed"] and "at most 10% of your capital in MSFT" in e["todo"]
    assert background.next_results("MSFT", date(2027, 1, 20))["size"] == background.size_text("MSFT")
    monkeypatch.setattr(background, "usual_move", lambda s: {"average_pct": 0.3, "largest_pct": 1.0, "count": 8})
    assert background.max_position_pct("MSFT") == 100
    monkeypatch.setattr(background, "usual_move", lambda s: None)
    assert background.size_text("MSFT") is None


def test_an_empty_earnings_answer_is_asked_again_soon(monkeypatch):
    clock, answers = [1000.0], []
    ahead = datetime.now(timezone.utc).date() + timedelta(days=30)
    ticker = lambda s: SimpleNamespace(calendar=answers.pop(0), info={"isEarningsDateEstimate": False})
    monkeypatch.setattr(events.settings, "data_mode", "live")
    monkeypatch.setattr(events.settings, "finnhub_api_key", "")
    monkeypatch.setattr(market_provider, "_yf", lambda: SimpleNamespace(Ticker=ticker))
    monkeypatch.setattr(events.time, "monotonic", lambda: clock[0])
    monkeypatch.setattr(events.source, "call", lambda kind, key, fetch, *a: fetch())
    monkeypatch.setattr(events, "_earnings_cache", {})
    answers += [{}, {"Earnings Date": [ahead]}, {}]
    assert real_earnings_dates("MSFT") == []
    clock[0] += events.NO_DATE_TTL + 1
    assert real_earnings_dates("MSFT") == [ahead] and "MSFT" in events._announced
    clock[0] += events.EARNINGS_TTL + 1
    assert real_earnings_dates("MSFT") == [ahead] and "MSFT" in events._announced  # one empty answer changes nothing
    assert answers == []
