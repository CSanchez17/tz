"""Daily record of the model portfolios on trial (core/model_portfolios.py), after the US close.

Prices come from Yahoo Finance: personal use only, so this is off with AUTH_MODE=on, like the market scan.
"""

import logging
import threading
from datetime import date, datetime, timedelta, timezone

import httpx
import numpy as np
import pandas as pd
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import settings
from app.core.model_portfolios import FUNDS, PORTFOLIOS, START_VALUE, advance
from app.db.models import ModelPortfolioDay
from app.db.session import SessionLocal
from app.services.market_hours import last_session
from app.services.market_scan import HEADERS, YAHOO

log = logging.getLogger(__name__)
DEMO_DAYS = 40  # length of the demo record
# From September 2000 to December 2026 with index funds that existed then: gain per year and worst loss, in percent.
# The two monthly rules depend on the day of the month on which they trade; these are averages over ten such days.
TESTED = {"sp500": (8.0, -55), "all_weather": (6.3, -22), "permanent": (6.8, -18), "dual_momentum": (9.5, -32), "hybrid": (9.4, -21)}
_lock = threading.Lock()


def enabled() -> bool:
    return settings.market_scan and settings.auth_mode == "off"


def _closes() -> pd.DataFrame:
    """Two years of daily closes of all funds with dividends included."""
    out = {}
    with httpx.Client(base_url=YAHOO, headers=HEADERS, timeout=30) as client:
        for fund in FUNDS:
            r = client.get(f"/v8/finance/chart/{fund}", params={"interval": "1d", "range": "2y"}).raise_for_status()
            res = r.json()["chart"]["result"][0]
            days = pd.to_datetime(np.array(res["timestamp"]) + res["meta"]["gmtoffset"], unit="s").normalize()
            s = pd.Series(res["indicators"]["adjclose"][0]["adjclose"], index=days, dtype=float).dropna()
            out[fund] = s[~s.index.duplicated(keep="last")]
    return pd.DataFrame(out).dropna()


def demo_closes(until: date) -> pd.DataFrame:
    days = pd.bdate_range(end=pd.Timestamp(until), periods=520)
    t = np.arange(len(days))
    return pd.DataFrame({f: 100 * np.exp(t * (k - 4) * 1e-4) + np.sin(t / 9 + k) for k, f in enumerate(FUNDS)}, index=days)


def run() -> bool:
    """Record the sessions since the last one. False when there is nothing new. The first run buys the portfolios."""
    if not enabled() or not _lock.acquire(blocking=False):
        return False
    try:
        demo = settings.data_mode == "demo"
        until = ((settings.demo_now or datetime.now(timezone.utc)) - timedelta(days=1)).date() if demo else last_session()
        with SessionLocal() as db:
            last = {p: _last(db, p) for p in PORTFOLIOS}
            if all(r and r.day >= until for r in last.values()):
                return False
            closes = demo_closes(until) if demo else _closes()
            closes = closes[closes.index.date <= until]
            if closes.empty or closes.index[-1].date() != until:
                raise RuntimeError(f"fund prices do not reach {until} yet")
            start = closes.index[-DEMO_DAYS if demo else -2].date()
            for portfolio, r in last.items():
                if r and r.day not in closes.index.date:
                    raise RuntimeError(f"no fund prices for {r.day}, the last recorded day")
                rows = advance(portfolio, closes, r.day, r.value, r.weights) if r else advance(portfolio, closes, start)
                db.add_all(ModelPortfolioDay(portfolio=portfolio, day=d, value=v, weights=w) for d, v, w in rows)
            db.commit()
        return True
    except Exception:  # tried again at the next hourly check
        log.exception("model portfolios failed")
        return False
    finally:
        _lock.release()


def _last(db: Session, portfolio: str) -> ModelPortfolioDay | None:
    q = select(ModelPortfolioDay).where(ModelPortfolioDay.portfolio == portfolio)
    return db.scalar(q.order_by(ModelPortfolioDay.day.desc()).limit(1))


def overview(db: Session) -> dict:
    out, start, end = [], None, None
    for portfolio, (name, rule, _) in PORTFOLIOS.items():
        q = select(ModelPortfolioDay.day, ModelPortfolioDay.value).where(ModelPortfolioDay.portfolio == portfolio)
        rows, last = db.execute(q.order_by(ModelPortfolioDay.day)).all(), _last(db, portfolio)
        if last is None:
            continue
        start, end = rows[0].day, last.day
        value = pd.Series([START_VALUE] + [r.value for r in rows])
        per_year, worst = TESTED[portfolio]
        out.append({
            "id": portfolio, "name": name, "rule": rule, "value": round(last.value, 2),
            "return_pct": round((last.value / START_VALUE - 1) * 100, 2),
            "worst_pct": round(float((value / value.cummax() - 1).min()) * 100, 2),
            "owns": [{"symbol": f, "name": FUNDS[f], "weight_pct": round(w * 100, 1)}
                     for f, w in sorted(last.weights.items(), key=lambda x: -x[1])],
            "tested": {"per_year_pct": per_year, "worst_pct": worst},
        })
    return {"start": start and start.isoformat(), "day": end and end.isoformat(), "start_value": START_VALUE, "portfolios": out}
