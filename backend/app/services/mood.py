"""Market mood: news tone, fear, policy uncertainty and war risk, each compared with its own last three years.

Background only. In tests since 2000 none of these gave a usable buy or sell signal (docs/ROADMAP.md), so nothing here
reaches the advice. Each part fails on its own without hiding the rest.
"""

import io
import logging
import time
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor

import httpx
import pandas as pd

from app.config import settings
from app.core import extreme_fear
from app.services import source
from app.services.market_provider import get_bars

log = logging.getLogger(__name__)
TTL = 12 * 3600.0  # the sources publish once a day at most, news tone once a week
FIRST_WAIT = 12.0
WINDOW = 756  # three years of trading days; the daily series have weekends too and are cut by date
_cache: dict[str, tuple[float, pd.Series]] = {}


def _download(url: str) -> io.BytesIO:
    return io.BytesIO(httpx.get(url, timeout=30, follow_redirects=True).raise_for_status().content)


def _news() -> pd.Series:
    d = pd.read_excel(_download("https://www.frbsf.org/wp-content/uploads/news_sentiment_data.xlsx"),
                      sheet_name="Data", engine="calamine").dropna()
    return pd.Series(d.iloc[:, 1].to_numpy(float), index=pd.to_datetime(d.iloc[:, 0]))


def _policy() -> pd.Series:
    d = pd.read_csv(_download("https://www.policyuncertainty.com/media/All_Daily_Policy_Data.csv")).dropna()
    days = pd.to_datetime(d[["year", "month", "day"]].astype(int))
    return pd.Series(d["daily_policy_index"].to_numpy(float), index=days).rolling(7).mean().dropna()


def _war() -> pd.Series:
    d = pd.read_excel(_download("https://www.matteoiacoviello.com/gpr_files/data_gpr_daily_recent.xls"), engine="calamine")
    d = d[["DAY", "GPRD_MA7"]].dropna()
    return pd.Series(d["GPRD_MA7"].to_numpy(float), index=pd.to_datetime(d["DAY"].astype(int).astype(str)))


def _fear() -> pd.Series:
    c = get_bars("^VIX", "INDEX", "1d", WINDOW)["close"]
    return c.set_axis(c.index.tz_localize(None))


def cached(key: str, fetch: Callable[[], pd.Series]) -> pd.Series:
    """The series, downloaded again after 12 hours; the last copy while its source does not answer."""
    hit = _cache.get(key)
    if hit and time.monotonic() - hit[0] < TTL:
        return hit[1]

    def update() -> pd.Series:
        s = fetch()
        _cache[key] = (time.monotonic(), s)
        return s

    try:
        return source.call(f"mood-{key}", key, update, source.WAIT if hit else FIRST_WAIT)
    except source.SourceDown:
        if hit:
            return hit[1]
        raise


def _saved(key: str, fetch: Callable[[], pd.Series]) -> pd.Series:
    if settings.data_mode == "demo":
        days = pd.date_range(end=(settings.demo_now or pd.Timestamp.now("UTC")).date(), periods=WINDOW, freq="D")
        s = pd.Series([100.0 + i % 7 for i in range(WINDOW)], index=days)
        s.iloc[-1] = {"news": 90.0, "war": 120.0}.get(key, 103.0)
        return s
    return cached(key, fetch)


# key, name, series, what low / normal / high means
PARTS: list[tuple[str, str, Callable[[], pd.Series], dict[str, str]]] = [
    ("news", "News mood", lambda: _saved("news", _news),
     {"low": "US economic news is gloomier than usual.", "normal": "US economic news has its usual tone.",
      "high": "US economic news is more positive than usual."}),
    ("fear", "Fear (VIX)", _fear,
     {"low": "Traders expect smaller price swings than usual.", "normal": "Traders expect the usual price swings.",
      "high": "Traders expect larger price swings than usual."}),
    ("policy", "Policy uncertainty", lambda: _saved("policy", _policy),
     {"low": "Newspapers write less than usual about unclear laws, taxes and tariffs.",
      "normal": "Newspapers write as much as usual about unclear laws, taxes and tariffs.",
      "high": "Newspapers write more than usual about unclear laws, taxes and tariffs."}),
    ("war", "War risk", lambda: _saved("war", _war),
     {"low": "Newspapers write less than usual about wars and threats.",
      "normal": "Newspapers write as much as usual about wars and threats.",
      "high": "Newspapers write more than usual about wars and threats."}),
]


def level(s: pd.Series) -> str:
    """high or low: more than one standard deviation from the average of the last three years."""
    last3 = s[s.index > s.index[-1] - pd.DateOffset(years=3)]
    spread = float(last3.std())
    z = (float(s.iloc[-1]) - float(last3.mean())) / spread if spread else 0.0
    return "high" if z > 1 else "low" if z < -1 else "normal"


def _part(part: tuple) -> dict:
    key, name, series, meaning = part
    try:
        s = series()
        lv = level(s)
        return {"key": key, "name": name, "level": lv, "text": meaning[lv], "date": s.index[-1].date().isoformat()}
    except Exception as e:
        log.warning("mood part %s failed: %s", key, e)
        return {"key": key, "name": name, "level": None, "text": "No data right now.", "date": None}


def market_mood() -> dict:
    with ThreadPoolExecutor(max_workers=len(PARTS)) as pool:
        parts = list(pool.map(_part, PARTS))
    try:
        fear = extreme_fear.state(get_bars("^VIX", "INDEX", "1d", 1500)["close"])
    except Exception as e:
        log.warning("extreme-fear state failed: %s", e)
        fear = None
    return {"parts": parts, "extreme_fear": fear}
