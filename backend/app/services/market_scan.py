"""Daily scan of the US stock market for the setups on trial (core/setups.py), after the close.

Prices come from Yahoo Finance: personal use only, so the scan and its tab are off with AUTH_MODE=on.
Only the setups and their pretend trades are stored, not the prices of all stocks.
"""

import logging
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta, timezone
from urllib.parse import quote

import httpx
import numpy as np
import pandas as pd
from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from app.config import settings
from app.core import setups
from app.db.models import MarketScan, Setup
from app.db.session import SessionLocal
from app.services import background, news_provider, news_sources
from app.services.market_hours import last_session
from app.services.market_provider import get_bars

log = logging.getLogger(__name__)
YAHOO = "https://query1.finance.yahoo.com"
HEADERS = {"User-Agent": "Mozilla/5.0"}
FIELDS = ("open", "high", "low", "close", "volume")
MIN_STOCKS = 1500  # fewer: the list failed, and the ranking would be wrong
MIN_LOADED = 0.9  # share of the listed stocks whose prices must arrive
MIN_VALUE = 5e5  # average traded per day in USD; the setups need more, this only saves downloads
CATCH_UP = 10  # sessions scanned at most after the app was off
GONE_DAYS = 14  # no prices for this long: the stock was delisted, its trade ends at the last known result
SHOW_DAYS = 14
NOTE_WAIT = 60.0  # seconds for results and headlines: nobody waits for this page, so let a slow source finish
TARGET = 200  # closed trades per setup before it is judged
_lock = threading.Lock()


def enabled() -> bool:
    return settings.market_scan and settings.auth_mode == "off"


# --- prices ---------------------------------------------------------------------------------------------------------


def _stocks(client: httpx.Client) -> dict[str, str]:
    """US-listed stocks and their names. Yahoo's "most shorted" list is not cut to a top part: it holds about 3,800
    stocks, nearly all that trade more than 200,000 shares a day."""
    out: dict[str, str] = {}
    start, total = 0, 1
    while start < total:
        r = client.get("/v1/finance/screener/predefined/saved",
                       params={"scrIds": "most_shorted_stocks", "count": 250, "start": start})
        r.raise_for_status()
        page = r.json()["finance"]["result"][0]
        for q in page["quotes"]:
            value = (q.get("averageDailyVolume3Month") or 0) * (q.get("regularMarketPrice") or 0)
            if q.get("quoteType") == "EQUITY" and value >= MIN_VALUE:
                out[q["symbol"]] = (q.get("shortName") or q["symbol"]).rstrip(", ")
        start, total = start + 250, page["total"]
    return out


def _year(client: httpx.Client, symbol: str) -> pd.DataFrame | None:
    """A year of daily bars, adjusted for splits. None: no answer; empty: Yahoo does not know the symbol."""
    for attempt in range(3):
        try:
            r = client.get(f"/v8/finance/chart/{quote(symbol)}", params={"interval": "1d", "range": "1y"})
            if r.status_code == 404:
                return pd.DataFrame(columns=FIELDS)
            r.raise_for_status()
            res = r.json()["chart"]["result"][0]
            q = res["indicators"]["quote"][0]
            days = pd.to_datetime(np.array(res["timestamp"]) + res["meta"]["gmtoffset"], unit="s", utc=True).normalize()
            df = pd.DataFrame({k: q[k] for k in FIELDS}, index=days, dtype=float).dropna()
            df = df[(df[["open", "low"]] > 0).all(axis=1)]
            return df[~df.index.duplicated(keep="last")]
        except (httpx.HTTPError, KeyError, IndexError, TypeError, ValueError):
            time.sleep(3 * (attempt + 1))
    return None


def _download(also: set[str]) -> tuple[setups.Panel, dict[str, str], dict[date, bool]]:
    """Prices of all stocks on the list and of `also` (open trades whose stock may have left the list), names, and the
    market light per day."""
    with httpx.Client(base_url=YAHOO, headers=HEADERS, timeout=30) as client:
        names = _stocks(client)
        if len(names) < MIN_STOCKS:
            raise RuntimeError(f"only {len(names)} stocks on the list")
        symbols = sorted(names.keys() | also)
        with ThreadPoolExecutor(max_workers=6) as pool:
            bars = {s: df for s, df in zip(symbols, pool.map(lambda s: _year(client, s), symbols)) if df is not None}
        index = _year(client, "^IXIC")
    if len(bars) < MIN_LOADED * len(symbols):
        raise RuntimeError(f"prices for only {len(bars)} of {len(symbols)} stocks")
    return to_panel(bars), names, _light(index["close"]) if index is not None and len(index) else {}


def to_panel(bars: dict[str, pd.DataFrame]) -> setups.Panel:
    bars = {s: df for s, df in bars.items() if len(df)}
    return {k: pd.DataFrame({s: df[k] for s, df in bars.items()}).sort_index() for k in FIELDS}


# --- scan -----------------------------------------------------------------------------------------------------------


def run() -> bool:
    """Scan the sessions that closed since the last scan. False when there is nothing new or a scan is running."""
    if not enabled() or not _lock.acquire(blocking=False):
        return False
    try:
        demo = settings.data_mode == "demo"
        until = _demo_day() if demo else last_session()
        with SessionLocal() as db:
            done = db.scalar(select(func.max(MarketScan.day)))
            still_open = set(db.scalars(select(Setup.symbol).where(Setup.kind != "base", Setup.closed.is_(False))))
        if done and done >= until:
            _retry_notes(done)
            return False
        t = time.monotonic()
        if demo:
            panel, names = demo_market(until)
            green = _light(get_bars("^IXIC", "INDEX", "1d", 300)["close"])
        else:
            panel, names, green = _download(still_open)
        panel = {k: df[df.index.date <= until] for k, df in panel.items()}
        days = panel["close"].index
        if len(days) < setups.MIN_ROWS or days[-1].date() != until:
            raise RuntimeError(f"prices end on {days[-1].date() if len(days) else None}, expected {until}")
        new = int((days.date > done).sum()) if done else CATCH_UP if demo else 1
        with SessionLocal() as db:
            _save(db, panel, names, green, min(new, CATCH_UP))
        log.info("market scan %s: %d stocks in %.0f s", until, panel["close"].shape[1], time.monotonic() - t)
        return True
    except Exception:  # tried again at the next hourly check
        log.exception("market scan failed")
        return False
    finally:
        _lock.release()


def _save(db: Session, panel: setups.Panel, names: dict[str, str], green: dict[date, bool], sessions: int) -> None:
    close = panel["close"]
    known = {tuple(r) for r in db.execute(select(Setup.kind, Setup.control, Setup.symbol, Setup.day))}
    db.execute(delete(Setup).where(Setup.kind == "base"))  # only today's list matters
    for s in setups.find(panel, sessions):
        symbol, day = s["symbol"], s["day"]
        if s["kind"] != "base" and (s["kind"], s["control"], symbol, day) in known:
            continue
        spark = close[symbol].loc[:pd.Timestamp(day, tz="UTC")].dropna().tail(63)
        note = _why(symbol, day, _bars(panel, symbol)) if s["kind"] == setups.PIVOT and not s["control"] else None
        db.add(Setup(**s, name=names.get(symbol, symbol)[:120], light=green.get(day), note=note,
                     spark=[round(float(x), 4) for x in spark]))
    db.flush()
    last = close.index[-1].date()
    for t in db.scalars(select(Setup).where(Setup.kind != "base", Setup.closed.is_(False))):
        r = setups.replay(_bars(panel, t.symbol), t.kind, t.day) if t.symbol in close else None
        for k, x in (r or {}).items():
            setattr(t, k, x)
        if not t.closed and last - (t.last_day or t.day) > timedelta(days=GONE_DAYS):
            t.closed = True
    db.add(MarketScan(day=last, stocks=close.shape[1], light=green.get(last)))
    db.commit()


def _bars(panel: setups.Panel, symbol: str) -> pd.DataFrame:
    return pd.DataFrame({k: df[symbol] for k, df in panel.items()}).dropna()


def _light(index_close: pd.Series) -> dict[date, bool]:
    return {d.date(): bool(x) for d, x in setups.light(index_close).items()}


def _retry_notes(last: date) -> None:
    """Ask again about the gaps of the last scan for which the news source did not answer."""
    with SessionLocal() as db:
        q = select(Setup).where(Setup.kind == setups.PIVOT, Setup.control.is_(False), Setup.day == last, Setup.note.is_(None))
        for s in db.scalars(q):
            s.note = _why(s.symbol, s.day, get_bars(s.symbol, "STOCK", "1d", 30))
        db.commit()


def _why(symbol: str, day: date, bars: pd.DataFrame) -> str | None:
    """What was known on the day of the gap: company results, and the latest headline. None: no answer, ask again later."""
    def near(news: list[dict]) -> list[str]:
        return [n["headline"] for n in news if n["headline"] and n["datetime"]
                and abs((datetime.fromisoformat(n["datetime"].replace("Z", "+00:00")).date() - day).days) <= 1][:1]

    parts = []
    try:
        times = background.results_times(symbol, fresh=True, wait=NOTE_WAIT)
        if any(bars.index[i].date() == day for i in background.reaction_bars(times, bars.index)):
            parts.append("Company results.")
        try:
            parts += near(news_provider.headlines(symbol, fresh=True, wait=NOTE_WAIT))
        except Exception:
            other = near(news_sources.others(symbol, "STOCK"))
            if not other:
                raise
            parts += other
    except Exception as e:
        log.warning("note failed for %s: %s", symbol, e)
        return None
    return " ".join(parts)[:300]


# --- what the tab shows -----------------------------------------------------------------------------------------------


def overview(db: Session) -> dict:
    scan = db.scalar(select(MarketScan).order_by(MarketScan.day.desc()).limit(1))
    if scan is None:
        return {"scan": None, "bases": [], "found": [], "trades": [], "results": [], "target": TARGET}
    since = scan.day - timedelta(days=SHOW_DAYS)
    mine = select(Setup).where(Setup.control.is_(False), Setup.kind != "base")
    trades = db.scalars(mine.where(Setup.entry.is_not(None)).order_by(Setup.day.desc(), Setup.symbol).limit(100)).all()
    bases = db.scalars(select(Setup).where(Setup.kind == "base")).all()
    return {
        "scan": {"day": scan.day.isoformat(), "stocks": scan.stocks, "light": scan.light},
        "bases": [s.to_dict() for s in sorted(bases, key=lambda s: s.level / s.close)],  # closest to the buy level first
        "found": [s.to_dict() for s in db.scalars(mine.where(Setup.day > since).order_by(Setup.day.desc(), Setup.symbol))],
        "trades": [s.to_dict() for s in trades],
        "results": [_result(db, kind, control) for kind in setups.NAMES for control in (False, True)],
        "target": TARGET,
    }


def _result(db: Session, kind: str, control: bool) -> dict:
    q = select(Setup.closed, Setup.result_r).where(Setup.kind == kind, Setup.control.is_(control), Setup.result_r.is_not(None))
    rows = db.execute(q).all()
    r = [x for closed, x in rows if closed]
    return {"kind": kind, "name": setups.NAMES[kind], "control": control, "closed": len(r), "open": len(rows) - len(r),
            "win_rate": round(sum(x > 0 for x in r) / len(r), 3) if r else None,
            "average_r": round(sum(r) / len(r), 2) if r else None}


# --- demo market: 80 quiet stocks, one ready base (BASEUP), one breakout that runs (BRKOUT), one gap that fails (GAPPER) ---


def _demo_day() -> date:
    return ((settings.demo_now or datetime.now(timezone.utc)) - timedelta(days=1)).date()


def demo_market(until: date) -> tuple[setups.Panel, dict[str, str]]:
    n = 252
    days = pd.date_range(end=pd.Timestamp(until, tz="UTC"), periods=n, freq="D")
    t, rng = np.arange(n), np.random.default_rng(7)

    def stock(close: np.ndarray, swing: np.ndarray | float, volume: np.ndarray | float = 1e6) -> pd.DataFrame:
        o = np.r_[close[0], close[:-1]]
        return pd.DataFrame({"open": o, "high": np.maximum(o, close) * (1 + swing), "low": np.minimum(o, close) * (1 - swing),
                             "close": close, "volume": volume}, index=days)

    def run_up(end: int) -> pd.DataFrame:  # doubles, then rests 20 days below its high with calmer and calmer days
        path = np.interp(t, [0, end - 60, end - 20, end - 17, end, end + 1, n + 8], [20, 20, 40, 37, 39.5, 42.5, 50])
        return stock(path, np.where(t > end - 5, 0.012, 0.025))

    bars = {f"DEMO{k:02d}": stock(50 + np.sin(t / 7 + k) + rng.normal(0, 0.2, n), 0.02) for k in range(80)}
    bars["BASEUP"], bars["BRKOUT"] = run_up(n - 1), run_up(n - 9)
    g = n - 8
    gap = stock(np.where(t < g, 30 + np.sin(t / 5) * 0.3, np.interp(t, [g, n - 1], [36, 31])), 0.01, np.where(t == g, 6e6, 1e6))
    gap.iloc[g, gap.columns.get_loc("open")] = 34.5
    gap.iloc[g, gap.columns.get_loc("low")] = 34.2
    bars["GAPPER"] = gap
    return to_panel(bars), {"BASEUP": "Demo base", "BRKOUT": "Demo breakout", "GAPPER": "Demo gap"}
