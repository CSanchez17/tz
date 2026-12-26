"""Market calendar: option expiries, index rebalances, exchange holidays and short days, Fed decisions, US inflation
(CPI) and jobs reports, earnings, and the days when early shareholders of a new listing may sell.

Everything except earnings (and share releases tied to them) is computed locally (exchange_calendars and the Fed's published schedule), so the calendar
works without API keys. Each event says what it means and what to do, in plain words.
"""

import logging
import time
from collections.abc import Iterable
from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo

import pandas as pd

from app.config import settings
from app.core.playbook import EventContext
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


# Days when shareholders from before the IPO may sell more shares, from the "Shares Eligible for Future Sale" and
# "Underwriting" sections of the final prospectus (SEC form 424B4: SPCX of 2026-06-12, ANT of 2026-11-19).
# symbol -> (latest date, quarter end or None, shares). With a quarter end the release comes sooner when two trading days after
# the results of that quarter are before the date.
SHARE_RELEASES: dict[str, list[tuple[str, str | None, str]]] = {
    "SPCX": [
        ("2027-03-18", None, "up to 10% of the shares of the holders with the extended lock-up"),
        ("2027-05-17", None, "up to 10% of the shares of the holders with the extended lock-up"),
        ("2027-06-14", None, "the founder's shares and up to 20% of the shares of the holders with the extended lock-up"),
    ],
    "ANT": [
        ("2027-01-05", None, "up to 303 million shares"),
        ("2027-01-19", None, "up to 353 million shares"),
        ("2027-02-02", None, "up to 353 million shares"),
        ("2027-05-17", "2027-03-31", "up to 3.0 billion shares"),
        ("2027-11-18", "2027-09-30", "up to 1.9 billion shares"),
    ],
}
# symbol -> (quarter end, calendar days after the results of that quarter, shares). None = the second trading day after them.
RELEASES_AFTER_RESULTS: dict[str, list[tuple[str, int | None, str]]] = {
    "SPCX": [
        ("2026-12-31", None, "up to 20% of the shares of the holders with the extended lock-up"),
        ("2027-03-31", None, "up to 20% of the shares of the holders with the extended lock-up"),
        ("2027-06-30", None, "all remaining shares of the holders with the extended lock-up"),
    ],
    "ANT": [
        ("2026-12-31", None, "up to 1.7 billion shares"),
        *[("2026-12-31", days, "up to 480 million shares") for days in (13, 27, 41, 55, 69)],
        *[("2027-03-31", days, "up to 447 million shares") for days in (34, 48, 62, 76)],
        ("2027-06-30", None, "up to 558 million shares"),
        *[("2027-06-30", days, "up to 502 million shares") for days in (27, 41, 55, 69, 83)],
    ],
}


def macro_times() -> list[datetime]:
    """Times of the high-impact US releases (CPI, jobs report, Fed decision). The playbook blocks new entries in
    the hours before each."""
    out = [datetime.fromisoformat(s).replace(hour=8, minute=30, tzinfo=NY) for s in CPI_RELEASES + JOBS_RELEASES]
    out += [datetime.fromisoformat(s).replace(hour=14, tzinfo=NY) for s in FOMC_DECISIONS]
    return sorted(t.astimezone(timezone.utc) for t in out)


# Average move of the day, up or down, in percent, January 2013 to December 2026: S&P 500 and Bitcoin (from late 2014).
USUAL_MOVE = {"fed": (0.76, 2.66), "cpi": (0.75, 2.94), "jobs": (0.83, 2.19)}
OTHER_DAYS = (0.69, 2.24)


def _usual(kind: str) -> str:
    sp, btc = USUAL_MOVE[kind]
    return (f"On such days the S&P 500 moved {sp}% on average since 2013, up or down (other days {OTHER_DAYS[0]}%), and "
            f"Bitcoin {btc}% (other days {OTHER_DAYS[1]}%). The date says nothing about the direction.")


def data_days(start: date, end: date) -> list[dict]:
    out = []
    for s in CPI_RELEASES:
        day = date.fromisoformat(s)
        if start <= day <= end:
            out.append(_event(
                day, "cpi", "US inflation report (CPI)", "high", "US",
                "The monthly consumer price index comes out at 08:30 New York time (14:30 in Germany). A surprise "
                "moves rate expectations, and with them stocks, bonds, the dollar and crypto. " + _usual("cpi"),
                "Don't open new positions in the hours before. Make sure every position has a stop.",
                at=datetime(day.year, day.month, day.day, 8, 30, tzinfo=NY)))
    for s in JOBS_RELEASES:
        day = date.fromisoformat(s)
        if start <= day <= end:
            out.append(_event(
                day, "jobs", "US jobs report", "high", "US",
                "The monthly employment report (payrolls, unemployment) comes out at 08:30 New York time "
                "(14:30 in Germany), before the US open. The first trading hour is often jumpy. " + _usual("jobs"),
                "Don't open new positions in the hours before. Let the first hour settle before acting.",
                at=datetime(day.year, day.month, day.day, 8, 30, tzinfo=NY)))
    return out


def _event(day: date, kind: str, title: str, impact: str, scope: str, what: str, todo: str,
           at: datetime | None = None, symbol: str | None = None, confirmed: bool = True) -> dict:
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
        "confirmed": confirmed,  # False: an estimate that can still move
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


def crypto_expiries(start: date, end: date) -> list[dict]:
    """Monthly Bitcoin and Ether option expiries on Deribit: the last Friday of the month at 08:00 UTC."""
    out = []
    for month in pd.period_range(start, end, freq="M"):
        last = month.end_time.date()
        day = last - timedelta(days=(last.weekday() - 4) % 7)
        if start <= day <= end:
            quarterly = day.month in (3, 6, 9, 12)
            out.append(_event(
                day, "crypto_expiry", f"{'Quarterly' if quarterly else 'Monthly'} Bitcoin and Ether options expiry",
                "medium", "Crypto",
                "Options on Bitcoin and Ether expire on Deribit, the largest exchange for them"
                f"{'; the quarterly expiry is the bigger one' if quarterly else ''}. Prices rose more than usual in the "
                "five days after it from 2020 to 2022, but no longer since 2023.",
                "No reason to buy or sell by itself. Prices can jump around the expiry; use limit orders.",
                at=datetime(day.year, day.month, day.day, 8, tzinfo=timezone.utc)))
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
            "conference. Stocks, bonds, the dollar and crypto often move sharply in the next hours. " + _usual("fed"),
            "Don't open new positions just before the announcement. Make sure every position has a stop. "
            "Wait for the daily close before acting on a signal from that day.",
            at=at,
        ))
    return out


_earnings_cache: dict[str, tuple[float, list[date]]] = {}
_announced: set[str] = set()  # symbols whose next earnings date the source marks as announced by the company
EARNINGS_TTL = 12 * 3600.0
NO_DATE_TTL = 900.0  # Yahoo also answers with an empty calendar when it refuses the request, so ask again soon


def earnings_dates(symbol: str, wait: float = source.WAIT) -> list[date]:
    """Upcoming earnings dates of a stock (yfinance in live mode; Finnhub when a key is set; fixed date in demo)."""
    if settings.data_mode == "demo":
        now = (settings.demo_now or datetime.now(timezone.utc)).date()
        return [now + timedelta(days=2)] if symbol == "DEMO" else []
    hit = _earnings_cache.get(symbol)
    if hit and time.monotonic() - hit[0] < (EARNINGS_TTL if hit[1] else NO_DATE_TTL):
        return hit[1]

    def fetch() -> list[date]:
        if settings.finnhub_api_key:
            from app.services.news_provider import earnings_dates as finnhub_dates

            dates = [d.date() for d in finnhub_dates(symbol, days=45)]
        else:
            from app.services.market_provider import _yf

            ticker = _yf().Ticker(symbol)
            cal = ticker.calendar or {}
            dates = [d if isinstance(d, date) else pd.Timestamp(d).date() for d in cal.get("Earnings Date", [])]
            if dates:
                _announced.discard(symbol)
            try:
                if dates and ticker.info.get("isEarningsDateEstimate") is False:
                    _announced.add(symbol)
            except Exception as e:  # the date is still useful without it
                log.warning("no estimate mark for the earnings date of %s: %s", symbol, e)
        if not dates:
            log.warning("no earnings date for %s", symbol)
            if hit and any(d >= datetime.now(timezone.utc).date() for d in hit[1]):
                dates = hit[1]  # a known date does not disappear because of one empty answer
        _earnings_cache[symbol] = (time.monotonic(), dates)
        return dates

    try:
        return source.call("earnings", symbol, fetch, wait)
    except source.SourceDown as e:
        log.warning("earnings dates failed for %s: %s", symbol, e.__cause__ or e)
        return hit[1] if hit else []


def playbook_context(symbol: str, asset_class: str, wait: float = source.WAIT) -> EventContext:
    """Results and macro dates the playbook blocks entries for."""
    from app.services.news_provider import macro_events  # news_provider uses this module

    # Demo: the fixed results date of DEMO is for the calendar; it would block the only hourly setup.
    has_results = asset_class == "STOCK" and settings.data_mode == "live"
    days = earnings_dates(symbol, wait) if has_results else []
    return EventContext(
        earnings_dates=[datetime(d.year, d.month, d.day, tzinfo=timezone.utc) for d in days],
        macro_events=macro_events(),
    )


def earnings(symbols: dict[str, str], start: date, end: date, held: set[str] = frozenset()) -> list[dict]:
    from app.services.background import size_text, usual_move_text  # background uses this module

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
                    ("You own it: decide before the report whether to keep the full position, reduce it or hedge. "
                     "A stop does not protect against an overnight gap." if own else
                     "Don't buy right before the report unless you accept a large gap either way.")
                    + (f" {size}" if (size := size_text(symbol)) else ""),
                    symbol=symbol, confirmed=symbol in _announced,
                ))
    return out


def _results_day(symbol: str, quarter_end: date) -> tuple[date, bool] | None:
    """When the results of a quarter came out or are expected, and whether that date is certain."""
    from app.services.background import results_times  # background uses this module

    def fits(d: date) -> bool:
        return 0 < (d - quarter_end).days <= 90

    past = [t.date() for t in results_times(symbol) if fits(t.date())]
    if past:
        return min(past), True
    ahead = [d for d in earnings_dates(symbol) if fits(d)]
    return (min(ahead), symbol in _announced) if ahead else None


def share_releases(symbols: dict[str, str], start: date, end: date, held: set[str] = frozenset()) -> list[dict]:
    """Days when shareholders from before the IPO may sell more shares."""
    nyse = _calendar("XNYS")

    def session(d: date, ahead: int = 0) -> date:
        first = nyse.date_to_session(pd.Timestamp(d), direction="next")
        return nyse.sessions_window(first, ahead + 1)[-1].date()

    out = []
    for symbol in symbols:
        found: list[tuple[date, bool, str]] = []
        for latest, quarter, shares in SHARE_RELEASES.get(symbol, []):
            day, sure = date.fromisoformat(latest), True
            if quarter and (results := _results_day(symbol, date.fromisoformat(quarter))):
                sooner = session(results[0] + timedelta(days=1), 1)
                if sooner < day:
                    day, sure = sooner, results[1]
            found.append((day, sure, shares))
        for quarter, days, shares in RELEASES_AFTER_RESULTS.get(symbol, []):
            if results := _results_day(symbol, date.fromisoformat(quarter)):
                next_day = results[0] + timedelta(days=1)
                found.append((session(next_day, 1) if days is None else session(results[0] + timedelta(days=days)), results[1], shares))
        for day, sure, shares in found:
            if start <= day <= end:
                out.append(_event(
                    day, "share_release", f"{symbol}: early shareholders may sell more shares",
                    "high" if symbol in held else "medium", symbol,
                    f"From this day {shares} from before the IPO may be sold. They are allowed to sell, they don't have "
                    "to. After the first eight releases of SpaceX the price went up as well as down, without a pattern.",
                    "No reason to buy or sell by itself. Expect more volume and use limit orders.",
                    symbol=symbol, confirmed=sure))
    return out


def for_symbol(symbol: str, asset_class: str, start: date, end: date, held: bool = False) -> list[dict]:
    """The coming events that matter for one asset, for its chart."""
    own = {symbol: asset_class}
    out = fed_days(start, end) + data_days(start, end) + earnings(own, start, end, {symbol} if held else set())
    out += share_releases(own, start, end, {symbol} if held else set())
    if asset_class == "CRYPTO":
        out += crypto_expiries(start, end)
    else:
        home = "Xetra" if symbol.endswith(".DE") else "US"
        out += [e for e in expiries(start, end) if e["kind"] == "quad_witching" and home == "US"]
        out += [e for e in exchange_days(start, end) if e["kind"] == "holiday" and e["scope"] == home]
    return _sorted(e for e in out if e["impact"] != "low")


def calendar(symbols: dict[str, str], start: date, end: date, held: set[str] = frozenset()) -> list[dict]:
    events = expiries(start, end) + exchange_days(start, end) + fed_days(start, end) + data_days(start, end)
    events += earnings(symbols, start, end, held) + share_releases(symbols, start, end, held)
    if "CRYPTO" in symbols.values():
        events += crypto_expiries(start, end)
    return _sorted(events)


def _sorted(events: Iterable[dict]) -> list[dict]:
    rank = {"high": 0, "medium": 1, "low": 2}
    return sorted(events, key=lambda e: (e["date"], rank[e["impact"]], e["title"]))
