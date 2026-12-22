"""Market calendar: option expiries, index rebalances, exchange holidays and short days, Fed decisions, US inflation
(CPI) and jobs reports, and earnings.

Everything except earnings is computed locally (exchange_calendars and the Fed's published schedule), so the calendar
works without API keys. Each event says what it means and what to do, in plain words.
"""

import logging
import time
from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo

import pandas as pd

from app.config import settings
from app.services import source
from app.services.market_hours import _calendar

log = logging.getLogger(__name__)
NY = ZoneInfo("America/New_York")

# Second day of each FOMC meeting; the statement comes at 14:00 New York time.
# Source: federalreserve.gov/monetarypolicy/fomccalendars.htm (2027 schedule revised 2026-11-12).
FOMC_DECISIONS = [
    "2026-01-28", "2026-03-18", "2026-04-29", "2026-06-17", "2026-07-29", "2026-09-16", "2026-10-28", "2026-12-09",
    "2027-01-27", "2027-03-17", "2027-04-28", "2027-06-09", "2027-07-28", "2027-09-15", "2027-11-17",
]
FOMC_NO_DECISION = ["2027-10-27"]  # monetary policy strategy meeting, no rate decision announced
FOMC_PROJECTIONS = {"2026-03-18", "2026-06-17", "2026-09-16", "2026-12-09", "2027-03-17", "2027-06-09",
                    "2027-09-15", "2027-11-17"}


# US data releases at 08:30 New York time. Source: bls.gov/schedule/news_release/cpi.htm and empsit.htm
# (checked 2026-12-21; BLS publishes the next year's dates in the autumn, extend the lists then).
CPI_RELEASES = [
    "2026-11-10", "2026-12-10", "2027-01-13", "2027-02-11", "2027-03-10", "2027-04-13", "2027-05-12", "2027-06-10",
    "2027-07-14", "2027-08-11", "2027-09-14", "2027-10-14", "2027-11-10", "2027-12-10",
]
JOBS_RELEASES = [
    "2026-11-06", "2026-12-04", "2027-01-08", "2027-02-05", "2027-03-05", "2027-04-02", "2027-05-07", "2027-06-04",
    "2027-07-02", "2027-08-06", "2027-09-03", "2027-10-08", "2027-11-05", "2027-12-03",
]


def macro_times() -> list[datetime]:
    """Times of the high-impact US releases (CPI, jobs report, Fed decision). The playbook blocks new entries in
    the hours before each."""
    out = [datetime.fromisoformat(s).replace(hour=8, minute=30, tzinfo=NY) for s in CPI_RELEASES + JOBS_RELEASES]
    out += [datetime.fromisoformat(s).replace(hour=14, tzinfo=NY) for s in FOMC_DECISIONS]
    return sorted(t.astimezone(timezone.utc) for t in out)


def data_days(start: date, end: date) -> list[dict]:
    out = []
    for s in CPI_RELEASES:
        day = date.fromisoformat(s)
        if start <= day <= end:
            out.append(_event(
                day, "cpi", "US inflation report (CPI)", "high", "US",
                "The monthly consumer price index comes out at 08:30 New York time (14:30 in Germany). A surprise "
                "moves rate expectations, and with them stocks, bonds, the dollar and crypto.",
                "Don't open new positions in the hours before. Make sure every position has a stop.",
                at=datetime(day.year, day.month, day.day, 8, 30, tzinfo=NY)))
    for s in JOBS_RELEASES:
        day = date.fromisoformat(s)
        if start <= day <= end:
            out.append(_event(
                day, "jobs", "US jobs report", "high", "US",
                "The monthly employment report (payrolls, unemployment) comes out at 08:30 New York time "
                "(14:30 in Germany), before the US open. The first trading hour is often jumpy.",
                "Don't open new positions in the hours before. Let the first hour settle before acting.",
                at=datetime(day.year, day.month, day.day, 8, 30, tzinfo=NY)))
    return out


def _event(day: date, kind: str, title: str, impact: str, scope: str, what: str, todo: str,
           at: datetime | None = None, symbol: str | None = None) -> dict:
    return {
        "date": day.isoformat(),
        "time": at.astimezone(timezone.utc).isoformat() if at else None,
        "kind": kind,
        "title": title,
        "impact": impact,  # high | medium | low
        "scope": scope,
        "symbol": symbol,
        "what": what,
        "todo": todo,
    }


def _third_friday(year: int, month: int) -> date:
    first = date(year, month, 1)
    return first + timedelta(days=(4 - first.weekday()) % 7 + 14)


def expiries(start: date, end: date) -> list[dict]:
    """Monthly US option expiries (third Friday, or the session before when it is a holiday); quarterly ones are
    quad witching and also the effective date of the S&P and Nasdaq quarterly rebalances (after the close)."""
    nyse = _calendar("XNYS")
    out = []
    y, m = start.year, start.month
    while date(y, m, 1) <= end:
        day = _third_friday(y, m)
        if not nyse.is_session(pd.Timestamp(day)):
            day = nyse.date_to_session(pd.Timestamp(day), direction="previous").date()
        close = nyse.session_close(pd.Timestamp(day)).to_pydatetime()
        if start <= day <= end:
            if m in (3, 6, 9, 12):
                out.append(_event(
                    day, "quad_witching", "Quad witching: quarterly expiry and index rebalance", "high", "US",
                    "Stock options, index options and index futures expire together. The S&P 500 and Nasdaq-100 "
                    "quarterly rebalances happen at the close, so volume is far above normal, mostly in the last "
                    "minutes of the session.",
                    "Avoid market orders near the close; use limit orders. Prices can jump at the close without news, "
                    "so don't read too much into today's candle. Futures roll to the next contract.",
                    at=close,
                ))
            else:
                out.append(_event(
                    day, "opex", "Monthly options expiry", "medium", "US",
                    "Monthly stock and index options expire. Prices of heavily traded stocks can be pulled towards "
                    "big option strikes during the day.",
                    "Expect more volume and odd moves late in the session. No action needed for long-term positions.",
                    at=close,
                ))
        y, m = (y + 1, 1) if m == 12 else (y, m + 1)
    return out


def exchange_days(start: date, end: date) -> list[dict]:
    """Holidays and early closes on the exchanges in use (NYSE for US symbols, Xetra for .DE)."""
    out = []
    for code, label in (("XNYS", "US"), ("XETR", "Xetra")):
        cal = _calendar(code)
        s, e = pd.Timestamp(start), pd.Timestamp(end)
        for ts, name in cal.regular_holidays.holidays(s, e, return_name=True).items():
            if ts.weekday() < 5:
                out.append(_event(
                    ts.date(), "holiday", f"{label} market closed: {name}", "medium", label,
                    f"No trading on {'US exchanges' if label == 'US' else 'Xetra'}. Prices don't update; crypto still trades.",
                    "Orders wait for the next session. Plan stops and entries for the day after.",
                ))
        for ts in cal.early_closes[(cal.early_closes >= s) & (cal.early_closes <= e)]:
            close = cal.session_close(ts).to_pydatetime()
            local = close.astimezone(NY if code == "XNYS" else ZoneInfo("Europe/Berlin")).strftime("%H:%M")
            out.append(_event(
                ts.date(), "early_close", f"{label} short day: closes {local} local time", "low", label,
                "The session ends early and volume is usually thin.",
                "Thin markets move more on small orders; place limit orders and expect the daily candle to close early.",
                at=close,
            ))
    return out


def fed_days(start: date, end: date) -> list[dict]:
    out = []
    for s in FOMC_DECISIONS + FOMC_NO_DECISION:
        day = date.fromisoformat(s)
        if not start <= day <= end:
            continue
        at = datetime(day.year, day.month, day.day, 14, 0, tzinfo=NY)
        if s in FOMC_NO_DECISION:
            out.append(_event(day, "fed", "Fed strategy meeting (no rate decision)", "low", "US",
                              "The Fed discusses its policy framework; no rate decision is scheduled.",
                              "Usually no action needed.", at=at))
            continue
        projections = " with new economic projections" if s in FOMC_PROJECTIONS else ""
        out.append(_event(
            day, "fed", f"Fed rate decision{projections}", "high", "US",
            "The Federal Reserve announces interest rates at 14:00 New York time, followed by the chair's press "
            "conference. Stocks, bonds, the dollar and crypto often move sharply in the next hours.",
            "Don't open new positions just before the announcement. Make sure every position has a stop. "
            "Wait for the daily close before acting on a signal from that day.",
            at=at,
        ))
    return out


_earnings_cache: dict[str, tuple[float, list[date]]] = {}
EARNINGS_TTL = 12 * 3600.0


def earnings_dates(symbol: str) -> list[date]:
    """Upcoming earnings dates of a stock (yfinance in live mode; Finnhub when a key is set; fixed date in demo)."""
    if settings.data_mode == "demo":
        now = (settings.demo_now or datetime.now(timezone.utc)).date()
        return [now + timedelta(days=2)] if symbol == "DEMO" else []
    hit = _earnings_cache.get(symbol)
    if hit and time.monotonic() - hit[0] < EARNINGS_TTL:
        return hit[1]

    def fetch() -> list[date]:
        if settings.finnhub_api_key:
            from app.services.news_provider import earnings_dates as finnhub_dates

            dates = [d.date() for d in finnhub_dates(symbol, days=45)]
        else:
            from app.services.market_provider import _yf

            cal = _yf().Ticker(symbol).calendar or {}
            dates = [d if isinstance(d, date) else pd.Timestamp(d).date() for d in cal.get("Earnings Date", [])]
        _earnings_cache[symbol] = (time.monotonic(), dates)
        return dates

    try:
        return source.call("earnings", symbol, fetch)
    except source.SourceDown as e:
        log.warning("earnings dates failed for %s: %s", symbol, e.__cause__ or e)
        return hit[1] if hit else []


def earnings(symbols: dict[str, str], start: date, end: date, held: set[str] = frozenset()) -> list[dict]:
    from app.services.background import usual_move_text  # background uses this module

    out = []
    for symbol, asset_class in symbols.items():
        if asset_class != "STOCK":
            continue
        for day in earnings_dates(symbol):
            if start <= day <= end:
                own = symbol in held
                usual = usual_move_text(symbol) or "The price often gaps 5-10% the next session."
                out.append(_event(
                    day, "earnings", f"{symbol} reports earnings", "high" if own else "medium", symbol,
                    "Quarterly results are published before the open or after the close. "
                    f"{usual} A stop does not hold in a gap.",
                    "You own it: decide before the report whether to keep the full position, reduce it or hedge. "
                    "A stop does not protect against an overnight gap." if own else
                    "Don't buy right before the report unless you accept a large gap either way.",
                    symbol=symbol,
                ))
    return out


def calendar(symbols: dict[str, str], start: date, end: date, held: set[str] = frozenset()) -> list[dict]:
    events = expiries(start, end) + exchange_days(start, end) + fed_days(start, end) + data_days(start, end) + earnings(symbols, start, end, held)
    rank = {"high": 0, "medium": 1, "low": 2}
    return sorted(events, key=lambda e: (e["date"], rank[e["impact"]], e["title"]))
