from datetime import date, datetime, timedelta, timezone

from app.core.playbook import event_block
from app.services import events, news_provider


def test_cpi_and_jobs_are_on_the_calendar_and_block_entries():
    days = events.calendar({}, date(2027, 1, 4), date(2027, 1, 15))
    titles = {(e["date"], e["title"]) for e in days}
    assert ("2027-01-08", "US jobs report") in titles and ("2027-01-13", "US inflation report (CPI)") in titles
    cpi = next(e for e in days if e["kind"] == "cpi")
    assert cpi["time"] == "2027-01-13T13:30:00+00:00"  # 08:30 New York in winter

    times = news_provider.macro_events()
    assert datetime(2027, 1, 13, 13, 30, tzinfo=timezone.utc) in times
    assert datetime(2027, 1, 27, 19, 0, tzinfo=timezone.utc) in times  # Fed decision 14:00 New York
    assert times == sorted(times)


def test_company_results_block_entries_without_a_finnhub_key(monkeypatch):
    monkeypatch.setattr(events.settings, "data_mode", "live")
    monkeypatch.setattr(events.settings, "finnhub_api_key", "")
    monkeypatch.setattr(events, "_earnings_cache", {"MSFT": (events.time.monotonic(), [date(2027, 1, 20)])})
    context = events.playbook_context("MSFT", "STOCK")
    results = datetime(2027, 1, 20, 15, 0, tzinfo=timezone.utc)
    assert event_block("STOCK", results - timedelta(days=2), context) == "earnings on 2027-01-20"
    assert event_block("STOCK", results - timedelta(days=3), context) is None
    assert event_block("STOCK", results + timedelta(days=1), context) is None
    assert events.playbook_context("SPY", "ETF").earnings_dates == []
