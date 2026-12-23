"""Finnhub company news and earnings calendar. The free key is for personal, non-commercial use only."""

from datetime import date, datetime, timedelta, timezone

import httpx

from app.config import settings
from app.services import source

BASE = "https://finnhub.io/api/v1"


def _get(path: str, **params) -> dict | list:
    r = httpx.get(f"{BASE}/{path}", params={**params, "token": settings.finnhub_api_key}, timeout=20)
    r.raise_for_status()
    return r.json()


def company_news(symbol: str, days: int = 3, limit: int = 30) -> list[dict]:
    if not settings.finnhub_api_key or settings.data_mode == "demo":
        return []
    today = date.today()
    items = _get("company-news", symbol=symbol, **{"from": str(today - timedelta(days=days)), "to": str(today)})
    return [
        {"headline": n.get("headline"), "summary": n.get("summary"), "source": n.get("source"), "url": n.get("url"),
         "datetime": datetime.fromtimestamp(n.get("datetime", 0), timezone.utc).isoformat()}
        for n in items[:limit]
    ]


def earnings_dates(symbol: str, days: int = 7) -> list[datetime]:
    """Earnings dates within +/- `days` of today (date precision; Finnhub gives bmo/amc only as a hint)."""
    if not settings.finnhub_api_key or settings.data_mode == "demo":
        return []
    today = date.today()
    data = _get("calendar/earnings", symbol=symbol, **{"from": str(today - timedelta(days=days)), "to": str(today + timedelta(days=days))})
    return [
        datetime.fromisoformat(e["date"]).replace(tzinfo=timezone.utc)
        for e in data.get("earningsCalendar", []) if e.get("date")
    ]


def macro_events() -> list[datetime]:
    """Built-in CPI, jobs-report and Fed decision times plus any extra times from MACRO_EVENTS."""
    from app.services.events import macro_times

    return sorted(macro_times() + [datetime.fromisoformat(s.replace("Z", "+00:00")) for s in settings.macro_events])


_news_cache: dict[tuple[str, int], tuple[float, list[dict]]] = {}
NEWS_TTL = 900.0


def headlines(symbol: str, limit: int = 8, fresh: bool = False, wait: float = 8) -> list[dict]:
    """Latest headlines for a symbol: Finnhub when a key is set, otherwise Yahoo Finance via yfinance (unofficial,
    personal use). Each item: headline, source, url, datetime (UTC ISO). `fresh`: fail instead of returning an old copy."""
    import time

    if settings.data_mode == "demo":
        now = settings.demo_now or datetime.now(timezone.utc)
        return [
            {"headline": f"{symbol}: demo headline about quarterly results", "source": "Demo", "url": None,
             "datetime": (now - timedelta(hours=3)).isoformat()},
            {"headline": f"{symbol} announces $200 million share offering (demo)", "source": "Demo", "url": None,
             "datetime": (now - timedelta(hours=20)).isoformat()},
            {"headline": f"Analyst note on {symbol} (demo)", "source": "Demo", "url": None,
             "datetime": (now - timedelta(days=1)).isoformat()},
        ]
    key = (symbol, limit)
    hit = _news_cache.get(key)
    if hit and time.monotonic() - hit[0] < NEWS_TTL:
        return hit[1]

    def fetch() -> list[dict]:
        if settings.finnhub_api_key and not any(c in symbol for c in "/^."):
            items = [{k: n[k] for k in ("headline", "source", "url", "datetime")} for n in company_news(symbol, days=3)]
        else:
            items = _yahoo_news(symbol, limit)
        items = sorted(items, key=lambda n: n["datetime"] or "", reverse=True)[:limit]
        _news_cache[key] = (time.monotonic(), items)
        return items

    try:
        return source.call("news", key, fetch, wait)
    except source.SourceDown:
        if hit and not fresh:
            return hit[1]
        raise


def _yahoo_news(symbol: str, limit: int) -> list[dict]:
    from app.services.market_provider import _yf

    ticker = symbol.replace("/", "-")  # BTC/USD -> BTC-USD on Yahoo
    out = []
    for n in _yf().Ticker(ticker).get_news(count=max(limit, 10)) or []:
        c = n.get("content") or n  # yfinance >= 0.2.50 nests the fields under "content"
        title = c.get("title")
        if not title:
            continue
        when = c.get("pubDate") or c.get("providerPublishTime")
        if isinstance(when, (int, float)):
            when = datetime.fromtimestamp(when, timezone.utc).isoformat()
        url = (c.get("canonicalUrl") or {}).get("url") or c.get("link")
        source = (c.get("provider") or {}).get("displayName") or c.get("publisher")
        out.append({"headline": title, "source": source, "url": url, "datetime": when})
    return out
