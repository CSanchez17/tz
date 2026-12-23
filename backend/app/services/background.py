"""Background for one asset: the next company results with the usual move on such days, and what is known about a large
move in the last sessions. Information only, never part of the advice."""

import logging
import time
from datetime import date, datetime, timezone
from zoneinfo import ZoneInfo

import httpx
import pandas as pd

from app.agents import news_check
from app.config import AssetClass, settings
from app.services import events, news_sources, sec_collector, source
from app.services.market_provider import get_bars

log = logging.getLogger(__name__)
NY = ZoneInfo("America/New_York")
RESULTS_TTL = 24 * 3600.0
RESULTS_USED = 12  # three years of quarterly results
MIN_RESULTS = 4
SHOW_DAYS = 14  # the results line appears this many days before the report
RECENT_BARS = 3  # look for a large move in the last three sessions
LARGE = 2.5  # times the normal daily move
_results: dict[str, tuple[float, list[pd.Timestamp]]] = {}


def results_times(symbol: str, fresh: bool = False, wait: float = source.WAIT) -> list[pd.Timestamp]:
    """When the company published past results (SEC form 8-K, item 2.02), New York time. Empty for foreign companies.
    `fresh`: fail instead of returning an old copy."""
    if settings.data_mode == "demo":
        end = pd.Timestamp(settings.demo_now or datetime.now(timezone.utc)).tz_convert(NY).normalize()
        return [end - pd.Timedelta(days=91 * k) + pd.Timedelta(hours=17) for k in range(1, 9)] if symbol == "DEMO" else []
    hit = _results.get(symbol)
    if hit and time.monotonic() - hit[0] < RESULTS_TTL:
        return hit[1]

    def fetch() -> list[pd.Timestamp]:
        out = sec_collector.results_times(symbol)
        _results[symbol] = (time.monotonic(), out)
        return out

    try:
        return source.call("sec", symbol, fetch, wait)
    except source.SourceDown as e:
        log.warning("past results failed for %s: %s", symbol, e.__cause__ or e)
        if fresh:
            raise
        return hit[1] if hit else []


def reaction_bars(times: list[pd.Timestamp], index: pd.DatetimeIndex) -> list[int]:
    """Position of the first daily bar that closed after each publication: the same day before 16:00 New York time,
    else the next session."""
    days = index.tz_localize(None).normalize()
    found = {
        int(days.searchsorted((t.normalize() + pd.Timedelta(days=int(t.hour >= 16))).tz_localize(None))) for t in times
    }
    return sorted(i for i in found if 0 < i < len(index))


def usual_move(symbol: str) -> dict | None:
    """Average and largest move on the last results days, in percent, up or down."""
    try:
        close = get_bars(symbol, "STOCK", "1d", 1500)["close"]
        at = reaction_bars(results_times(symbol), close.index)[-RESULTS_USED:]
    except Exception:
        log.warning("usual results move failed for %s", symbol, exc_info=True)
        return None
    if len(at) < MIN_RESULTS:
        return None
    moves = close.pct_change().abs().iloc[at] * 100
    return {"average_pct": round(float(moves.mean()), 1), "largest_pct": round(float(moves.max()), 1), "count": len(at)}


def usual_move_text(symbol: str) -> str | None:
    m = usual_move(symbol)
    return m and (f"On its last {m['count']} results days {symbol} moved {m['average_pct']}% on average, up or down "
                  f"(largest {m['largest_pct']}%).")


def max_position_pct(symbol: str) -> float | None:
    """Largest share of the capital in this stock over its results, in percent: a gap of twice the usual move against it
    then costs `plan_risk_pct` of the capital. About 85% of the results days of 82 large US companies stayed within that."""
    m = usual_move(symbol)
    if not m or not m["average_pct"]:
        return None
    return round(min(100.0, settings.plan_risk_pct / (2 * m["average_pct"]) * 100), 1)


def size_text(symbol: str) -> str | None:
    limit = max_position_pct(symbol)
    return limit and (f"Size over the results: at most {limit:g}% of your capital in {symbol}, so that a gap of twice the usual "
                      f"move costs about {settings.plan_risk_pct:g}% of it. A larger gap costs more.")


def next_results(symbol: str, today: date) -> dict | None:
    day = min((d for d in events.earnings_dates(symbol) if 0 <= (d - today).days <= SHOW_DAYS), default=None)
    if day is None:
        return None
    return {"date": day.isoformat(), "text": usual_move_text(symbol) or "Prices often jump on such days.",
            "size": size_text(symbol)}


def _market(symbol: str, asset_class: AssetClass) -> tuple[str, AssetClass, str]:
    if asset_class == "CRYPTO" and symbol != "BTC/USD":
        return "BTC/USD", "CRYPTO", "Bitcoin"
    return "^GSPC", "INDEX", "the S&P 500"


def _headlines(symbol: str, asset_class: AssetClass, name: str | None, day: date) -> list[dict]:
    """Up to two headlines from the day before to the day after the move, tagged ones first."""
    try:
        news = news_sources.headlines(symbol, asset_class, name)
    except Exception as e:
        log.warning("news failed for %s: %s", symbol, e)
        return []
    near = [n for n in news if n["headline"] and n["datetime"]
            and abs((datetime.fromisoformat(n["datetime"].replace("Z", "+00:00")).date() - day).days) <= 1]

    def counts(n: dict) -> bool:
        t = news_check.tag(n["headline"], symbol, name)
        return bool(t and t["kind"] in ("warning", "good"))

    return [{k: n[k] for k in ("headline", "url")} for n in sorted(near, key=counts, reverse=True)[:2]]


def large_move(symbol: str, asset_class: AssetClass, name: str | None = None) -> dict | None:
    """The latest unusually large daily move of the last sessions and what happened around it, or None."""
    close = get_bars(symbol, asset_class, "1d", 1500)["close"]
    ret = close.pct_change()
    normal = ret.rolling(60).std().shift(1)
    big = [i for i in range(max(len(ret) - RECENT_BARS, 1), len(ret)) if abs(ret.iloc[i]) >= LARGE * normal.iloc[i] > 0]
    if not big:
        return None
    i = big[-1]
    move, day = float(ret.iloc[i]), close.index[i].date()

    reasons = []
    if asset_class == "STOCK" and i in reaction_bars(results_times(symbol), close.index):
        reasons.append("the company had just published results")
    other, other_class, label = _market(symbol, asset_class)
    if symbol == other:
        reasons.append("this is the whole US market")
    else:
        try:
            m = get_bars(other, other_class, "1d", 30)["close"].pct_change()
            m = m[[d.date() == day for d in m.index]]
            if len(m) and m.iloc[0] * move > 0 and abs(m.iloc[0]) >= max(0.01, abs(move) / 2):
                reasons.append(f"the whole market moved too ({label} {m.iloc[0] * 100:+.1f}%)")
        except Exception as e:
            log.warning("market move unavailable: %s", e)
    news = _headlines(symbol, asset_class, name, day)
    if reasons:
        text = f"Likely reason: {' and '.join(reasons)}."
    elif news:
        known = "Neither the whole market nor known company results explain it." if asset_class == "STOCK" else "The whole market does not explain it."
        text = f"{known} Headlines around that day:"
    else:
        text = "No clear reason found, and no headlines around that day."
    return {"date": day.isoformat(), "move_pct": round(move * 100, 1),
            "times_normal": round(abs(move) / float(normal.iloc[i]), 1), "text": text, "headlines": news}


def background(symbol: str, asset_class: AssetClass, name: str | None = None) -> dict:
    today = (settings.demo_now or datetime.now(timezone.utc)).date()
    try:
        move = large_move(symbol, asset_class, name)
    except Exception:
        log.warning("large move check failed for %s", symbol, exc_info=True)
        move = None
    return {"results": next_results(symbol, today) if asset_class == "STOCK" else None, "move": move}
