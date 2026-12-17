"""Finnhub company news and earnings calendar. The free key is for personal, non-commercial use only."""

from datetime import date, datetime, timedelta, timezone

import httpx

from app.config import settings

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
    return [datetime.fromisoformat(s.replace("Z", "+00:00")) for s in settings.macro_events]
