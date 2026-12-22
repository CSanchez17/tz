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
def _ticker_map() -> dict[str, int]:
    with _client() as c:
        data = c.get("https://www.sec.gov/files/company_tickers.json").raise_for_status().json()
    return {row["ticker"].upper(): int(row["cik_str"]) for row in data.values()}


def _submissions(ticker: str) -> dict | None:
    """The company's latest filings as columns; None for tickers without company filings (ETFs, crypto, foreign)."""
    cik = _ticker_map().get(ticker.upper().replace(".", "-"))
    if cik is None:
        return None
    with _client() as c:
        return c.get(f"https://data.sec.gov/submissions/CIK{cik:010d}.json").raise_for_status().json() | {"cik": cik}


def company_facts(ticker: str) -> dict | None:
    """Every number the company reported in its yearly and quarterly filings (a few MB). None for tickers without filings."""
    cik = _ticker_map().get(ticker.upper().replace(".", "-"))
    if cik is None:
        return None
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


def filing_text(url: str, max_chars: int) -> str:
    """Plain text of a filing document, truncated to `max_chars`."""
    with _client() as c:
        html = c.get(url).raise_for_status().text
    text = re.sub(r"<(script|style)[^>]*>.*?</\1>", " ", html, flags=re.S | re.I)
    text = unescape(re.sub(r"<[^>]+>", " ", text))
    return re.sub(r"\s+", " ", text).strip()[:max_chars]
