"""US recession and interest rates, shown beside the chart patterns. Background only, nothing here reaches the advice.

Every rule uses only what is known on the day. Official recession dates are no use for that: they come out months later.

recession  the three-month average of the unemployment rate is 0.5 points above its lowest of the twelve months before
           (Sahm rule); from 0.3 points on it counts as rising
warning    the 10-year interest rate was below the 3-month one (21-day average) on a day of the last twelve months
fed        the Fed's target rate against six months ago

HISTORY holds how the 26 Ws of the S&P 500 ended that closed above their middle peak since 1962. There the Fed is
measured by the 3-month interest rate (up more than 0.25 points in six months), because the target is only known for
recent decades.
"""

import logging
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor

import httpx
import pandas as pd

from app.config import settings
from app.services.market_provider import get_bars
from app.services.mood import cached

log = logging.getLogger(__name__)
UNEMPLOYMENT_URL = "https://api.bls.gov/publicAPI/v1/timeseries/data/LNS14000000"  # the last three years, no key
FED_URL = "https://markets.newyorkfed.org/api/rates/unsecured/effr/last/250.json"
RECESSION, RISING = 0.5, 0.3
YEAR, HALF_YEAR = 252, 126  # trading days

# part -> state -> (Ws that reached their target, Ws in that situation)
HISTORY = {
    "recession": {"yes": (6, 7), "no": (10, 19)},
    "warning": {"yes": (6, 11), "no": (10, 15)},
    "fed": {"raising": (9, 14), "other": (7, 12)},
}


def _json(url: str) -> dict:
    return httpx.get(url, timeout=30, follow_redirects=True).raise_for_status().json()


def parse_unemployment(data: dict) -> pd.Series:
    """Rate per month. A month without a survey (October 2025) stays in as a gap."""
    rows = {pd.Period(f"{r['year']}-{r['period'][1:]}", "M"): pd.to_numeric(r["value"], errors="coerce")
            for r in data["Results"]["series"][0]["data"] if r["period"] != "M13"}
    return pd.Series(rows, dtype=float).sort_index().asfreq("M")


def parse_fed(data: dict) -> pd.Series:
    """Upper end of the target range per trading day."""
    rows = {pd.Timestamp(r["effectiveDate"]): r["targetRateTo"] for r in data["refRates"]}
    return pd.Series(rows, dtype=float).sort_index().dropna()


def _demo(kind: str) -> pd.Series:
    end = pd.Timestamp((settings.demo_now or pd.Timestamp.now("UTC")).date())
    if kind == "unemployment":
        return pd.Series(4.1, index=pd.period_range(end=end.to_period("M") - 1, periods=36, freq="M"))
    days = pd.bdate_range(end=end, periods=280)
    if kind == "curve":
        return pd.Series(0.7, index=days)
    return pd.Series([4.0] * 270 + [4.25] * 10, index=days)


def unemployment() -> pd.Series:
    if settings.data_mode == "demo":
        return _demo("unemployment")
    return cached("unemployment", lambda: parse_unemployment(_json(UNEMPLOYMENT_URL)))


def fed_target() -> pd.Series:
    if settings.data_mode == "demo":
        return _demo("fed")
    return cached("fed", lambda: parse_fed(_json(FED_URL)))


def curve() -> pd.Series:
    """10-year minus 3-month US interest rate per day."""
    if settings.data_mode == "demo":
        return _demo("curve")
    long, short = (get_bars(s, "INDEX", "1d", YEAR + 30)["close"] for s in ("^TNX", "^IRX"))
    return (long - short).dropna()


def sahm(rate: pd.Series) -> float:
    """Points the three-month average is above its lowest of the twelve months before."""
    average = rate.rolling(3, min_periods=2).mean()
    return round(float(average.iloc[-1] - average.iloc[-13:-1].min()), 2)


def _past(part: str, state: str, when: str) -> str:
    hit, cases = HISTORY[part][state]
    return f"{when}, {hit} of {cases} Ws reached their target."


def _recession() -> dict:
    rate = unemployment()
    rise, now = sahm(rate), float(rate.dropna().iloc[-1])
    month = rate.dropna().index[-1].strftime("%B %Y")
    if rise >= RECESSION:
        state, label = "yes", "Visible"
        text = f"Unemployment ({now:.1f}% in {month}) has risen as fast as in past recessions. One is under way or just over."
    elif rise >= RISING:
        state, label = "no", "Not yet"
        text = f"Unemployment ({now:.1f}% in {month}) is rising, but not yet as fast as in past recessions."
    else:
        state, label = "no", "Not visible"
        text = f"Unemployment ({now:.1f}% in {month}) is not rising as it does in a recession."
    past = _past("recession", state, "With a recession visible" if state == "yes" else "With none visible")
    if state == "no":
        past += " In 7 of the 9 failures a recession came soon or had just begun, and unemployment did not show it yet."
    return {"state": state, "label": label, "text": text, "past": past}


def _warning() -> dict:
    gap = curve().rolling(21).mean().dropna()
    now, on = float(gap.iloc[-1]), bool((gap.iloc[-YEAR:] < 0).any())
    text = (f"The 10-year interest rate is {abs(now):.1f} points {'above' if now >= 0 else 'below'} the 3-month one"
            + (". It was below it in the last twelve months, which often comes before a recession." if on and now >= 0
               else ", which often comes before a recession." if on
               else " and was not below it in the last twelve months."))
    return {"state": "yes" if on else "no", "label": "Yes" if on else "None", "text": text,
            "past": _past("warning", "yes" if on else "no", "With this warning" if on else "Without this warning")}


def _fed() -> dict:
    target = fed_target()
    now, before = float(target.iloc[-1]), float(target.iloc[-min(HALF_YEAR, len(target))])
    state = "raising" if now > before else "cutting" if now < before else "steady"
    changed = target[target != target.shift()].index[1:]  # the first row is only the start of the data
    text = f"The upper end of the Fed's target rate is {now:.2f}%, " + (
        "the same as six months ago." if state == "steady" else f"against {before:.2f}% six months ago.")
    if len(changed):
        text += f" Last change: {changed[-1]:%d %b %Y}."
    past = _past("fed", "raising" if state == "raising" else "other",
                 "With rising rates" if state == "raising" else "Without rising rates")
    if state == "raising":
        past += " Those took about 78 trading days, against 48 without rising rates."
    return {"state": state, "label": state.capitalize(), "text": text, "past": past}


PARTS: list[tuple[str, str, Callable[[], dict]]] = [
    ("recession", "US recession", _recession),
    ("warning", "Recession warning", _warning),
    ("fed", "Fed rates", _fed),
]


def _part(part: tuple[str, str, Callable[[], dict]]) -> dict:
    key, name, read = part
    try:
        return {"key": key, "name": name, **read()}
    except Exception:
        log.warning("economy part %s failed", key, exc_info=True)
        return {"key": key, "name": name, "state": None, "label": "–", "text": "No data right now.", "past": None}


def summary(states: dict[str, str | None]) -> str:
    """One line for the chart reading; parts without data are named as such."""
    recession = {"yes": "a US recession is visible", "no": "no US recession visible"}.get(
        states["recession"] or "", "no data on a US recession")
    if states["warning"] == "yes":
        recession += ", but interest rates warn of one" if states["recession"] == "no" else ", and interest rates warn of one"
    fed = {"raising": "the Fed is raising rates, so a W may take longer", "cutting": "the Fed is cutting rates",
           "steady": "the Fed keeps rates steady"}.get(states["fed"] or "", "no data on the Fed")
    return f"{recession[0].upper()}{recession[1:]}; {fed}."


def background() -> dict:
    with ThreadPoolExecutor(max_workers=len(PARTS)) as pool:
        parts = list(pool.map(_part, PARTS))
    return {"summary": summary({p["key"]: p["state"] for p in parts}), "parts": parts}
