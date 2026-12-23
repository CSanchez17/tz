"""Pretend account of 1,000 for each watched asset that follows "What to do now", next to buying and holding.

It buys everything at BUY / HOLD, sells everything at STAY OUT and does nothing in between. The advice comes from the last
daily close; the trade is made afterwards, at the latest hourly close while the exchange is open, so no trade uses a price
from before the advice. Each account starts at its first such price and is never restarted: symbols taken off the watchlist
go on. Fees and slippage are paid on each trade; dividends are not counted.
"""

import logging
import threading
from collections import defaultdict
from datetime import datetime, timedelta, timezone

import pandas as pd
from sqlalchemy import select
from sqlalchemy.orm import Session

from app import auth
from app.config import AssetClass, settings, symbol_info
from app.db.models import SimAccount, SimTrade
from app.db.session import SessionLocal
from app.services import analysis
from app.services import watchlist as wl_service
from app.services.market_hours import is_open
from app.services.market_provider import get_bars
from app.services.quotes import quotes

log = logging.getLogger(__name__)
START_VALUE = 1_000.0
MAX_AGE = timedelta(hours=2)  # of the latest hourly close
SPLIT = 0.05  # a saved daily close that moved by more: the source re-based its prices after a split
_lock = threading.Lock()


def enabled() -> bool:
    return settings.auth_mode == "off"


def _now() -> datetime:
    return settings.demo_now or datetime.now(timezone.utc)


def _cost() -> float:
    return (settings.fee_bps + settings.slippage_bps) / 10_000


def _tradable(symbol: str, asset_class: AssetClass, quote: dict | None) -> bool:
    if not quote or quote["stale"] or not (asset_class == "CRYPTO" or is_open(symbol, _now())):
        return False
    return _now() - (datetime.fromisoformat(quote["as_of"]) + timedelta(hours=1)) <= MAX_AGE


def _adjust_for_split(account: SimAccount, daily: pd.DataFrame) -> None:
    """After a split the source divides all old prices: own more shares at a lower price, for the same money."""
    ref = pd.Timestamp(account.ref_day, tz="UTC")
    same_day = daily["close"][daily.index.normalize() == ref]
    if not same_day.empty:
        factor = account.ref_close / float(same_day.iloc[-1])
        if abs(factor - 1) > SPLIT:
            account.shares *= factor
            account.start_price /= factor
    account.ref_day, account.ref_close = daily.index[-1].date(), float(daily["close"].iloc[-1])


def _step(db: Session, symbol: str, asset_class: AssetClass, row: dict, price: float) -> None:
    daily = get_bars(symbol, asset_class, "1d", 60)
    account = db.get(SimAccount, symbol)
    if account is None:
        account = SimAccount(symbol=symbol, asset_class=asset_class, started_at=_now(), start_price=price, cash=START_VALUE,
                             shares=0.0, ref_day=daily.index[-1].date(), ref_close=float(daily["close"].iloc[-1]))
        db.add(account)
    else:
        _adjust_for_split(account, daily)
    verdict = row["verdict"]
    if verdict["action"] == "BUY / HOLD" and not account.shares:
        side, amount = "BUY", account.cash
        shares = amount / (price * (1 + _cost()))
        account.shares, account.cash = shares, 0.0
    elif verdict["action"] == "STAY OUT" and account.shares:
        side, shares = "SELL", account.shares
        amount = shares * price * (1 - _cost())
        account.shares, account.cash = 0.0, amount
    else:
        return
    db.add(SimTrade(symbol=symbol, side=side, at=_now(), price=price, shares=shares, amount=amount,
                    reason=verdict["headline"][:160]))


def run() -> None:
    """Follow the advice of every asset whose exchange is open now."""
    if not enabled() or not _lock.acquire(blocking=False):
        return
    try:
        with SessionLocal() as db:
            followed = {a.symbol: a.asset_class for a in db.scalars(select(SimAccount))}
            followed |= wl_service.current(auth.owner_id())
            prices = quotes({s: ac for s, ac in followed.items() if ac != "INDEX"})
            due = {s: followed[s] for s, q in prices.items() if _tradable(s, followed[s], q)}
            for row in analysis.overview(due) if due else []:
                symbol = row["symbol"]
                if row["error"] or row["stale"]:
                    continue
                try:
                    _step(db, symbol, due[symbol], row, prices[symbol]["last"])
                    db.commit()
                except Exception:  # tried again at the next run
                    log.exception("simulation failed for %s", symbol)
                    db.rollback()
    except Exception:
        log.exception("simulation failed")
    finally:
        _lock.release()


def _iso(at: datetime) -> str:
    return (at if at.tzinfo else at.replace(tzinfo=timezone.utc)).isoformat()  # SQLite drops the time zone


def overview(db: Session) -> dict:
    accounts = {a.symbol: a for a in db.scalars(select(SimAccount))}
    watched = {s: ac for s, ac in wl_service.current(auth.owner_id()).items() if ac != "INDEX"}
    symbols = watched | {s: a.asset_class for s, a in accounts.items() if s not in watched}
    names = wl_service.names(auth.owner_id())
    prices = quotes(symbols)
    trades, bought, wins = [], {}, defaultdict(list)
    for t in db.scalars(select(SimTrade).order_by(SimTrade.at, SimTrade.id)):
        row = {"symbol": t.symbol, "side": t.side, "at": _iso(t.at), "price": t.price, "amount": round(t.amount, 2),
               "reason": t.reason, "result_pct": None}
        if t.side == "BUY":
            bought[t.symbol] = t
        else:
            row["result_pct"] = round((t.amount / bought[t.symbol].amount - 1) * 100, 2)
            wins[t.symbol].append(row["result_pct"] > 0)
        trades.append(row)
    rows, totals = [], {}
    for symbol, asset_class in symbols.items():
        info = symbol_info(symbol, asset_class)
        row = {"symbol": symbol, "name": names.get(symbol, info["name"]), "currency": info["currency"], "state": "waiting",
               "since": None, "value": None, "return_pct": None, "hold_return_pct": None}
        a, quote = accounts.get(symbol), prices.get(symbol)
        if a:
            row |= {"state": "invested" if a.shares else "cash",
                    "since": _iso(bought[symbol].at if a.shares else a.started_at)}
            if quote:
                value = a.cash + a.shares * quote["last"]
                hold = START_VALUE * quote["last"] / (a.start_price * (1 + _cost()))
                row |= {"value": round(value, 2), "return_pct": round((value / START_VALUE - 1) * 100, 2),
                        "hold_return_pct": round((hold / START_VALUE - 1) * 100, 2)}
                t = totals.setdefault(info["currency"], {"currency": info["currency"], "start": 0.0, "value": 0.0, "hold": 0.0})
                t["start"] += START_VALUE
                t["value"] += value
                t["hold"] += hold
        rows.append(row)
    closed = [w for each in wins.values() for w in each]
    return {
        "start_value": START_VALUE,
        "since": min((_iso(a.started_at) for a in accounts.values()), default=None),
        "cost_pct": round(_cost() * 100, 3),
        "closed": len(closed), "won": sum(closed),
        "totals": [t | {k: round(t[k], 2) for k in ("start", "value", "hold")} for _, t in sorted(totals.items())],
        "accounts": rows,
        "trades": trades[::-1],
    }
