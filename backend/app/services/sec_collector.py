"""SEC EDGAR filings. SEC requires a descriptive User-Agent with contact info and max 10 requests/second."""

import re
from datetime import date, timedelta
from functools import lru_cache
from html import unescape

import httpx
import pandas as pd

from app.config import settings

FORMS = {"10-K", "10-Q", "8-K", "4"}


def _client() -> httpx.Client:
    return httpx.Client(headers={"User-Agent": settings.sec_user_agent}, timeout=30, follow_redirects=True)


@lru_cache(maxsize=1)
def _companies() -> dict[str, dict]:
    with _client() as c:
        data = c.get("https://www.sec.gov/files/company_tickers.json").raise_for_status().json()
    return {row["ticker"].upper(): row for row in data.values()}


def _company(ticker: str) -> dict | None:
    return _companies().get(ticker.upper().replace(".", "-"))


def company_name(ticker: str) -> str | None:
    """The registered name, e.g. "Tesla, Inc."."""
    row = _company(ticker)
    return row and row["title"]


def _submissions(ticker: str) -> dict | None:
    """The company's latest filings as columns; None for tickers without company filings (ETFs, crypto, foreign)."""
    row = _company(ticker)
    if row is None:
        return None
    cik = int(row["cik_str"])
    with _client() as c:
        return c.get(f"https://data.sec.gov/submissions/CIK{cik:010d}.json").raise_for_status().json() | {"cik": cik}


def company_facts(ticker: str) -> dict | None:
    """Every number the company reported in its yearly and quarterly filings (a few MB). None for tickers without filings."""
    row = _company(ticker)
    if row is None:
        return None
    cik = int(row["cik_str"])
    with _client() as c:
        r = c.get(f"https://data.sec.gov/api/xbrl/companyfacts/CIK{cik:010d}.json")
        return None if r.status_code == 404 else r.raise_for_status().json()


def results_times(ticker: str) -> list[pd.Timestamp]:
    """When the company published its results (form 8-K, item 2.02), New York time."""
    data = _submissions(ticker)
    if data is None:
        return []
    recent = data["filings"]["recent"]
    return [
        pd.Timestamp(at).tz_convert("America/New_York")
        for form, items, at in zip(recent["form"], recent["items"], recent["acceptanceDateTime"])
        if form == "8-K" and "2.02" in items.split(",")
    ]


def recent_filings(ticker: str, days: int = 30) -> list[dict]:
    """10-K, 10-Q, 8-K and Form 4 filings of the last `days` days, newest first."""
    if settings.data_mode == "demo":
        return []
    data = _submissions(ticker)
    if data is None:
        return []
    cik, recent = int(data["cik"]), data["filings"]["recent"]
    since = date.today() - timedelta(days=days)
    out = []
    for form, filed, acc, doc in zip(recent["form"], recent["filingDate"], recent["accessionNumber"], recent["primaryDocument"]):
        if form in FORMS and date.fromisoformat(filed) >= since:
            url = f"https://www.sec.gov/Archives/edgar/data/{cik}/{acc.replace('-', '')}/{doc}"
            out.append({"form": form, "filed": filed, "url": url})
    return out


# What an 8-K reports, by item number. Items that say nothing on their own (exhibits, "other events") are left out.
EVENTS = {
    "1.01": "a major agreement", "1.02": "the end of a major agreement", "1.03": "bankruptcy", "1.05": "a cyberattack",
    "2.01": "a completed purchase or sale of a business", "2.02": "results", "2.03": "new debt",
    "2.05": "restructuring costs", "2.06": "a large write-down", "3.01": "a delisting notice",
    "3.02": "a private sale of shares", "4.01": "a change of auditor",
    "4.02": "a restatement of earlier results", "5.01": "a change of control",
    "5.02": "a change among directors or top managers", "5.07": "shareholder vote results",
}
REPORTS = {"10-K": "its annual report", "10-Q": "its quarterly report"}


def filing_news(ticker: str, days: int) -> list[dict]:
    """The company's reports and announcements (10-K, 10-Q, 8-K) of the last `days` days as headlines, newest first.
    `items`: the item numbers of an 8-K. The headline is None when they say nothing on their own (services/filings.py
    reads the text)."""
    data = _submissions(ticker)
    if data is None:
        return []
    cik, recent = data["cik"], data["filings"]["recent"]
    since = pd.Timestamp.now(tz="UTC") - pd.Timedelta(days=days)
    out = []
    for form, items, at, acc, doc in zip(recent["form"], recent["items"], recent["acceptanceDateTime"],
                                         recent["accessionNumber"], recent["primaryDocument"]):
        numbers = [i for i in items.split(",") if i != "9.01"] if form == "8-K" else []  # 9.01 = attached documents
        what = REPORTS.get(form) or " and ".join(EVENTS[i] for i in numbers if i in EVENTS)
        if (what or numbers) and pd.Timestamp(at) >= since:
            out.append({"headline": f"{ticker} {'published' if form in REPORTS else 'reported'} {what} ({form})" if what else None,
                        "items": numbers, "source": "SEC filing", "datetime": pd.Timestamp(at).isoformat(),
                        "url": f"https://www.sec.gov/Archives/edgar/data/{cik}/{acc.replace('-', '')}/{doc}"})
    return out


def filing_text(url: str, max_chars: int) -> str:
    """Plain text of a filing document, truncated to `max_chars`."""
    with _client() as c:
        html = c.get(url).raise_for_status().text
    text = re.sub(r"<(script|style)[^>]*>.*?</\1>", " ", html, flags=re.S | re.I)
    text = unescape(re.sub(r"<[^>]+>", " ", text))
    return re.sub(r"\s+", " ", text).strip()[:max_chars]
