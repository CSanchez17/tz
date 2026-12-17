"""SEC EDGAR filings. SEC requires a descriptive User-Agent with contact info and max 10 requests/second."""

import re
from datetime import date, timedelta
from functools import lru_cache
from html import unescape

import httpx

from app.config import settings

FORMS = {"10-K", "10-Q", "8-K", "4"}


def _client() -> httpx.Client:
    return httpx.Client(headers={"User-Agent": settings.sec_user_agent}, timeout=30, follow_redirects=True)


@lru_cache(maxsize=1)
def _ticker_map() -> dict[str, int]:
    with _client() as c:
        data = c.get("https://www.sec.gov/files/company_tickers.json").raise_for_status().json()
    return {row["ticker"].upper(): int(row["cik_str"]) for row in data.values()}


def recent_filings(ticker: str, days: int = 30) -> list[dict]:
    """10-K, 10-Q, 8-K and Form 4 filings of the last `days` days, newest first."""
    if settings.data_mode == "demo":
        return []
    cik = _ticker_map().get(ticker.upper())
    if cik is None:  # ETFs and crypto have no company filings
        return []
    with _client() as c:
        recent = c.get(f"https://data.sec.gov/submissions/CIK{cik:010d}.json").raise_for_status().json()["filings"]["recent"]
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
