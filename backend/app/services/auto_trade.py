"""Auto mode of the practice account: the app trades the pretend money by the move the user follows for each asset.

It buys an equal part of the account at BUY / HOLD, sells everything at STAY OUT, sells half once at KEEP HALF and does
nothing in between. An asset is traded while its exchange is open. What the user bought by hand is sold by the same moves.
No order goes to a broker.
"""

import logging
import threading

from sqlalchemy import select
from sqlalchemy.orm import Session

from app import plans
from app.config import settings
from app.db.models import User
from app.db.session import SessionLocal
from app.services import analysis, practice
from app.services import watchlist as wl_service
from app.services.quotes import quotes
from app.services.simulation import HALF, advice, tradable

log = logging.getLogger(__name__)
PERIOD = {"daily": "Day", "monthly": "Month", "long": "Year"}
MIN_PART = 0.5  # of the planned amount: with less free money it waits instead of buying crumbs
_lock = threading.Lock()  # one run at a time, so no asset is bought twice


def is_on(db: Session, user_id: int) -> bool:
    return bool(db.scalar(select(User.auto_trade).where(User.id == user_id)))


def switch(db: Session, user_id: int, on: bool) -> None:
    with _lock:  # a running round ends first
        db.get(User, user_id).auto_trade = on
        db.commit()
    if on:
        run(user_id)


def _follow(db: Session, user: User) -> None:
    watched = wl_service.current(user.id)
    if settings.auth_mode == "on":
        covered = plans.active(watched, user.plan)
        watched = {s: ac for s, ac in watched.items() if s in covered}
    _, held, trades = practice.replay(db, user.id)
    followed = {s: h["asset_class"] for s, h in held.items()} | watched
    prices = quotes(followed)
    due = {s: ac for s, ac in followed.items() if tradable(s, ac, prices.get(s))}
    if not due:
        return
    last_side = {t["symbol"]: t["side"] for t in trades}
    holding_of = wl_service.holdings(user.id)
    sells, buys = [], []
    for row in analysis.overview(due):
        if row["error"] or row["stale"]:
            continue
        symbol = row["symbol"]
        holding = holding_of.get(symbol) or "daily"
        action, why = advice(row, holding)
        reason = f"{PERIOD[holding]}: {why}"[:160]
        if symbol in held and (action == "STAY OUT" or action == "KEEP HALF" and last_side[symbol] == "BUY"):
            sells.append((symbol, HALF if action == "KEEP HALF" else 1.0, reason))
        elif action == "BUY / HOLD" and symbol in watched and last_side.get(symbol) != "BUY":
            buys.append((symbol, reason))

    def trade(symbol: str, side: str, amount: float | None, share: float | None, reason: str) -> bool:
        try:
            practice.trade(db, user.id, symbol, due[symbol], side, amount, share, reason)  # type: ignore[arg-type]
            return True
        except Exception as e:  # tried again at the next run
            log.warning("auto trade failed for %s: %s", symbol, e)
            db.rollback()
            return False

    for symbol, share, reason in sells:
        trade(symbol, "SELL", None, share, reason)
    if not buys:
        return
    account = practice.overview(db, user.id)
    cash, part = account["cash"], account["total"] / len(watched)
    values = {h["symbol"]: h["value"] or h["cost"] for h in account["holdings"]}
    for symbol, reason in buys:
        wanted = part - values.get(symbol, 0.0)
        amount = round(min(wanted, cash), 2)
        if amount >= max(wanted * MIN_PART, 1.0) and trade(symbol, "BUY", amount, None, reason):
            cash -= amount


def run(user_id: int | None = None) -> None:
    """One round for every user with auto mode on, or for one of them."""
    with _lock, SessionLocal() as db:
        q = select(User).where(User.auto_trade, User.disabled.is_(False))
        for user in db.scalars(q if user_id is None else q.where(User.id == user_id)).all():
            try:
                _follow(db, user)
            except Exception:
                log.exception("auto mode failed for user %s", user.id)
                db.rollback()
