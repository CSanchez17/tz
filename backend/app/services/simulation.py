"""Pretend accounts that follow the Day, Month and Year moves of the Game page, next to buying and holding: 1,000 for each
watched asset and holding time.

An account buys with all its cash at BUY / HOLD, sells everything at STAY OUT, sells half at KEEP HALF and does nothing in
between. The advice comes from the last daily close (Day) or the last close of a month (Month, Year); the trade is made afterwards, at the latest hourly close while the exchange is open, so no trade uses a price
from before the advice. Each account starts at its first such price and is never restarted: symbols taken off the watchlist
go on. Fees and slippage are paid on each trade; dividends are not counted.
An index is traded at its own level, as if it could be bought.
"""

import logging
import threading
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from typing import get_args

import pandas as pd
from sqlalchemy import select
from sqlalchemy.orm import Session

from app import auth
from app.config import AssetClass, settings, symbol_info
from app.core.holding import Holding
from app.db.models import SimAccount, SimTrade
from app.db.session import SessionLocal
from app.services import analysis
from app.services import watchlist as wl_service
from app.services.market_hours import is_open
from app.services.market_provider import get_bars
from app.services.practice import split_factor, trading_cost
from app.services.quotes import quotes

log = logging.getLogger(__name__)
START_VALUE = 1_000.0
HALF = 0.5
HOLDINGS = get_args(Holding)
Key = tuple[str, str]  # symbol, holding time
MAX_AGE = timedelta(hours=2)  # of the latest hourly close
_lock = threading.Lock()


def enabled() -> bool:
    return settings.auth_mode == "off"


def _now() -> datetime:
    return settings.demo_now or datetime.now(timezone.utc)


def tradable(symbol: str, asset_class: AssetClass, quote: dict | None) -> bool:
    """The exchange is open and the latest hourly close is fresh."""
    if not quote or quote["stale"] or not (asset_class == "CRYPTO" or is_open(symbol, _now())):
        return False
    return _now() - (datetime.fromisoformat(quote["as_of"]) + timedelta(hours=1)) <= MAX_AGE


def _adjust_for_split(account: SimAccount, daily: pd.DataFrame) -> None:
    factor = split_factor(daily, account.ref_day, account.ref_close)
    account.shares *= factor
    account.start_price /= factor
    account.ref_day, account.ref_close = daily.index[-1].date(), float(daily["close"].iloc[-1])


def advice(row: dict, holding: Holding) -> tuple[str, str]:
    """The action for a holding time and why, as on the Game page."""
    if holding == "daily":
        return row["verdict"]["action"], row["verdict"]["headline"]
    return row["longer"][holding]["action"], row["longer"][holding]["text"]


def _step(db: Session, symbol: str, asset_class: AssetClass, holding: Holding, advice: tuple[str, str], price: float) -> None:
    daily = get_bars(symbol, asset_class, "1d", 60)
    account = db.get(SimAccount, (symbol, holding))
    if account is None:
        account = SimAccount(symbol=symbol, holding=holding, asset_class=asset_class, started_at=_now(), start_price=price,
                             cash=START_VALUE, shares=0.0, ref_day=daily.index[-1].date(),
                             ref_close=float(daily["close"].iloc[-1]))
        db.add(account)
    else:
        _adjust_for_split(account, daily)
    action, reason = advice
    if action == "BUY / HOLD" and account.cash:
        side, amount = "BUY", account.cash
        shares = amount / (price * (1 + trading_cost()))
        account.shares, account.cash = account.shares + shares, 0.0
    elif account.shares and (action == "STAY OUT" or action == "KEEP HALF" and not account.cash):
        side, shares = "SELL", account.shares * (HALF if action == "KEEP HALF" else 1)
        amount = shares * price * (1 - trading_cost())
        account.shares, account.cash = account.shares - shares, account.cash + amount
    else:
        return
    db.add(SimTrade(symbol=symbol, holding=holding, side=side, at=_now(), price=price, shares=shares, amount=amount,
                    reason=reason[:160]))


def run() -> None:
    """Follow the advice of every asset whose exchange is open now."""
    if not enabled() or not _lock.acquire(blocking=False):
        return
    try:
        with SessionLocal() as db:
            followed = {a.symbol: a.asset_class for a in db.scalars(select(SimAccount))}
            followed |= wl_service.current(auth.owner_id())
            prices = quotes(followed)
            due = {s: followed[s] for s, q in prices.items() if tradable(s, followed[s], q)}
            for row in analysis.overview(due) if due else []:
                symbol = row["symbol"]
                if row["error"] or row["stale"]:
                    continue
                for holding in HOLDINGS:
                    try:
                        _step(db, symbol, due[symbol], holding, advice(row, holding), prices[symbol]["last"])
                        db.commit()
                    except Exception:  # tried again at the next run
                        log.exception("simulation failed for %s, %s", symbol, holding)
                        db.rollback()
    except Exception:
        log.exception("simulation failed")
    finally:
        _lock.release()


def _iso(at: datetime) -> str:
    return (at if at.tzinfo else at.replace(tzinfo=timezone.utc)).isoformat()  # SQLite drops the time zone


def _trades(db: Session) -> tuple[list[dict], dict[Key, datetime]]:
    """All trades with the result of each sale, oldest first, and when each account last bought."""
    out, paid, bought = [], defaultdict(float), {}
    for t in db.scalars(select(SimTrade).order_by(SimTrade.at, SimTrade.id)):
        key, result = (t.symbol, t.holding), None
        if t.side == "BUY":
            paid[key] += t.amount
            bought[key] = t.at
        else:  # the long-term rule only ever sells half, the others everything
            cost = paid[key] * (HALF if t.holding == "long" else 1)
            paid[key] -= cost
            result = round((t.amount / cost - 1) * 100, 2)
        out.append({"symbol": t.symbol, "holding": t.holding, "side": t.side, "at": _iso(t.at), "price": t.price,
                    "amount": round(t.amount, 2), "reason": t.reason, "result_pct": result})
    return out, bought


def overview(db: Session) -> dict:
    accounts = {(a.symbol, a.holding): a for a in db.scalars(select(SimAccount))}
    watched = wl_service.current(auth.owner_id())
    symbols = watched | {a.symbol: a.asset_class for a in accounts.values() if a.symbol not in watched}
    names = wl_service.names(auth.owner_id())
    prices = quotes(symbols)
    trades, bought = _trades(db)
    rows, totals = [], {}
    for symbol, asset_class in symbols.items():
        info, quote = symbol_info(symbol, asset_class), prices.get(symbol)
        results = {}
        for holding in HOLDINGS:
            row = {"state": "waiting", "since": None, "value": None, "return_pct": None, "hold_return_pct": None}
            if a := accounts.get((symbol, holding)):
                row |= {"state": "half" if a.shares and a.cash else "invested" if a.shares else "cash",
                        "since": _iso(bought[symbol, holding] if a.shares else a.started_at)}
                if quote:
                    value = a.cash + a.shares * quote["last"]
                    hold = START_VALUE * quote["last"] / (a.start_price * (1 + trading_cost()))
                    row |= {"value": round(value, 2), "return_pct": round((value / START_VALUE - 1) * 100, 2),
                            "hold_return_pct": round((hold / START_VALUE - 1) * 100, 2)}
                    t = totals.setdefault((HOLDINGS.index(holding), info["currency"]), {
                        "holding": holding, "currency": info["currency"], "start": 0.0, "value": 0.0, "hold": 0.0})
                    t["start"] += START_VALUE
                    t["value"] += value
                    t["hold"] += hold
            results[holding] = row
        rows.append({"symbol": symbol, "name": names.get(symbol, info["name"]), "currency": info["currency"], "results": results})
    started = {h: [_iso(a.started_at) for a in accounts.values() if a.holding == h] for h in HOLDINGS}
    return {
        "start_value": START_VALUE,
        "since": {h: min(at, default=None) for h, at in started.items()},
        "cost_pct": round(trading_cost() * 100, 3),
        "totals": [t | {k: round(t[k], 2) for k in ("start", "value", "hold")} for _, t in sorted(totals.items())],
        "accounts": rows,
        "trades": trades[::-1],
    }
