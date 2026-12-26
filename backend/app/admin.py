"""Admin pages (AUTH_MODE=on): list accounts, change a plan by hand (beta users, before payments), disable an
account. Admins are the emails in ADMIN_EMAILS; the role is set at each sign-in."""

from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from app.auth import require_admin
from app.db.models import OWNER_EMAIL, AuthSession, ContractNotice, User, WatchlistItem
from app.db.session import get_db
from app.services import watchlist as wl_service

router = APIRouter(prefix="/api/admin", tags=["admin"])


def _iso(dt):
    return dt.isoformat() if dt else None


def _row(user: User, symbols: int) -> dict:
    return {"id": user.id, "email": user.email, "role": user.role, "plan": user.plan, "disabled": user.disabled,
            "verified": user.email_verified_at is not None, "created_at": _iso(user.created_at),
            "last_login_at": _iso(user.last_login_at), "symbols": symbols}


@router.get("/users")
def list_users(db: Session = Depends(get_db), _: User = Depends(require_admin)) -> list[dict]:
    counts = dict(db.execute(select(WatchlistItem.user_id, func.count()).group_by(WatchlistItem.user_id)).all())
    users = db.scalars(select(User).where(User.email != OWNER_EMAIL).order_by(User.created_at, User.id))
    return [_row(u, counts.get(u.id, 0)) for u in users]


@router.get("/notices")
def list_notices(db: Session = Depends(get_db), _: User = Depends(require_admin)) -> list[dict]:
    """Cancellations and withdrawals received, newest first. No payments run yet: act on them by hand."""
    rows = db.scalars(select(ContractNotice).order_by(ContractNotice.received_at.desc(), ContractNotice.id.desc()))
    return [{"id": n.id, "kind": n.kind, "name": n.name, "email": n.email, "contract": n.contract,
             "cancel_type": n.cancel_type, "reason": n.reason, "effective": n.effective,
             "has_account": n.user_id is not None, "received_at": _iso(n.received_at)} for n in rows]


class UserUpdate(BaseModel):
    plan: Literal["free", "pro", "premium"] | None = None
    disabled: bool | None = None


@router.patch("/users/{user_id}")
def update_user(user_id: int, body: UserUpdate, db: Session = Depends(get_db),
                me: User = Depends(require_admin)) -> dict:
    user = db.get(User, user_id)
    if user is None or user.email == OWNER_EMAIL:
        raise HTTPException(404, "account not found")
    if body.disabled and user.id == me.id:
        raise HTTPException(400, "You cannot disable your own account")
    if body.plan is not None:
        user.plan = body.plan
    if body.disabled is not None:
        user.disabled = body.disabled
        if body.disabled:
            db.execute(delete(AuthSession).where(AuthSession.user_id == user.id))  # signed out at once
    db.commit()
    wl_service.reset_cache()  # the scanned symbol set depends on plans and disabled accounts
    count = db.scalar(select(func.count()).where(WatchlistItem.user_id == user.id)) or 0
    return _row(user, count)
