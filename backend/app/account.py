"""The signed-in user's own data (AUTH_MODE=on): download everything (GDPR Art. 15, 20) and delete the account
(Art. 17). Tables are found by their `user_id` column, so a new per-user table is covered without changes here."""

from datetime import date, datetime

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.auth import COOKIE, _hasher
from app.config import settings
from app.db.models import Base, ContractNotice, User
from app.db.session import get_db
from app.services import watchlist as wl_service

router = APIRouter(prefix="/api/account", tags=["account"])

SECRET_COLUMNS = {"password_hash", "token_hash"}  # never exported
KEPT_ON_DELETE = {ContractNotice.__tablename__}  # proof of received cancellations/withdrawals (legal retention)


def _user(request: Request, db: Session) -> User:
    if settings.auth_mode != "on":
        raise HTTPException(404, "Only in the edition with accounts (AUTH_MODE=on)")
    signed_in = getattr(request.state, "user", None)
    user = db.get(User, signed_in.id) if signed_in else None
    if user is None:
        raise HTTPException(401, "Sign in to continue")
    return user


def _json(value):
    return value.isoformat() if isinstance(value, (datetime, date)) else value


def _user_tables():
    return [t for t in Base.metadata.sorted_tables if "user_id" in t.c and t.name != User.__tablename__]


@router.get("/export")
def export(request: Request, db: Session = Depends(get_db)) -> JSONResponse:
    """Everything stored about the signed-in user, as one JSON file."""
    user = _user(request, db)
    data: dict = {"account": {c.name: _json(getattr(user, c.name)) for c in User.__table__.columns
                              if c.name not in SECRET_COLUMNS}}
    for table in _user_tables():
        cols = [c for c in table.c if c.name not in SECRET_COLUMNS]
        rows = db.execute(select(*cols).where(table.c.user_id == user.id)).mappings()
        data[table.name] = [{k: _json(v) for k, v in r.items()} for r in rows]
    stamp = datetime.now().strftime("%Y-%m-%d")
    return JSONResponse(data, headers={"Content-Disposition": f'attachment; filename="traderz-data-{stamp}.json"'})


class DeleteIn(BaseModel):
    password: str = Field(max_length=128)


@router.post("/delete", status_code=204)
def delete_account(body: DeleteIn, request: Request, response: Response, db: Session = Depends(get_db)) -> None:
    """Deletes the account and everything that belongs to it, after the password is entered again.
    Cancellations and withdrawals received stay as proof, without the link to the deleted account."""
    user = _user(request, db)
    if not _hasher.verify(body.password, user.password_hash):
        raise HTTPException(403, "Wrong password")
    for table in reversed(_user_tables()):
        if table.name in KEPT_ON_DELETE:
            db.execute(table.update().where(table.c.user_id == user.id).values(user_id=None))
        else:
            db.execute(delete(table).where(table.c.user_id == user.id))
    db.delete(user)
    db.commit()
    wl_service.reset_cache()
    response.delete_cookie(COOKIE, path="/")
