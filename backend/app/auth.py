"""Accounts for the multi-user edition (AUTH_MODE=on): register, verify email, sign in/out, reset password.

Sessions live in the database; the browser holds a random token in an HttpOnly cookie and only its SHA-256 is
stored. Passwords are hashed with Argon2id. With AUTH_MODE=off (private install) nothing here is enforced.
"""

import hashlib
import re
import secrets
import threading
import time
from collections import defaultdict, deque
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pwdlib import PasswordHash
from pydantic import BaseModel, Field
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.config import settings
from app.db.models import OWNER_EMAIL, AuthSession, Consent, EmailToken, User
from app import plans
from app.db.session import SessionLocal, get_db
from app.services import mailer

COOKIE = "tz_session"
VERIFY_HOURS = 24
RESET_HOURS = 1
EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")

_hasher = PasswordHash.recommended()  # Argon2id
_DUMMY_HASH = _hasher.hash("not-a-real-password")  # keeps unknown-email logins as slow as real ones

router = APIRouter(prefix="/api/auth", tags=["auth"])


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _aware(dt: datetime) -> datetime:
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)  # SQLite returns naive UTC


def _digest(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def _email(raw: str) -> str:
    email = raw.strip().lower()
    if len(email) > 254 or not EMAIL_RE.match(email):
        raise HTTPException(422, "Enter a valid email address")
    return email


class _Limiter:
    """Sliding-window attempt counter per key (per process; enough for a single uvicorn worker)."""

    def __init__(self) -> None:
        self._hits: dict[str, deque[float]] = defaultdict(deque)
        self._lock = threading.Lock()

    def check(self, key: str, limit: int, window_s: int) -> None:
        now = time.monotonic()
        with self._lock:
            hits = self._hits[key]
            while hits and now - hits[0] > window_s:
                hits.popleft()
            if len(hits) >= limit:
                raise HTTPException(429, "Too many attempts. Wait a few minutes and try again.")
            hits.append(now)


limiter = _Limiter()


def _ip(request: Request) -> str:
    return request.client.host if request.client else "?"


# --- current user ------------------------------------------------------------------------------------------

_owner_id: int | None = None


def owner_id() -> int:
    """Id of the built-in owner account (created by migration 0004). With AUTH_MODE=off every request runs as it."""
    global _owner_id
    if _owner_id is None:
        with SessionLocal() as db:
            uid = db.scalar(select(User.id).where(User.email == OWNER_EMAIL))
            if uid is None:
                user = User(email=OWNER_EMAIL, password_hash="!", email_verified_at=_now(), role="admin", plan="premium")
                db.add(user)
                db.commit()
                uid = user.id
            _owner_id = uid
    return _owner_id


def current_user_id(request: Request) -> int:
    """FastAPI dependency: the signed-in user (set by the sign-in middleware), or the owner when AUTH_MODE=off."""
    user = getattr(request.state, "user", None)
    return user.id if user is not None else owner_id()


def current_plan(request: Request) -> str | None:
    """FastAPI dependency: the signed-in user's plan, or None (no limits) when AUTH_MODE=off."""
    user = getattr(request.state, "user", None)
    return user.plan if user is not None else None


def require_admin(request: Request) -> User:
    """FastAPI dependency for /api/admin: a signed-in admin. The single-user install has no admin pages."""
    user = getattr(request.state, "user", None)
    if settings.auth_mode == "off":
        raise HTTPException(404, "Not available without sign-in (AUTH_MODE=off)")
    if user is None or user.role != "admin":
        raise HTTPException(403, "Admins only")
    return user


# --- sessions ------------------------------------------------------------------------------------------------


def user_for_token(token: str | None) -> User | None:
    """The signed-in user of a session cookie, or None. Extends the session once it is a day old (sliding expiry)."""
    if not token:
        return None
    with SessionLocal() as db:
        sess = db.get(AuthSession, _digest(token))
        if sess is None or _aware(sess.expires_at) <= _now():
            return None
        user = db.get(User, sess.user_id)
        if user is None or user.disabled:
            return None
        full = _now() + timedelta(days=settings.session_days)
        if full - _aware(sess.expires_at) > timedelta(days=1):
            sess.expires_at = full
            db.commit()
        db.expunge(user)
        return user


def _start_session(db: Session, user: User, response: Response) -> None:
    token = secrets.token_urlsafe(32)
    db.add(AuthSession(token_hash=_digest(token), user_id=user.id,
                       expires_at=_now() + timedelta(days=settings.session_days)))
    response.set_cookie(COOKIE, token, max_age=settings.session_days * 86400, httponly=True,
                        secure=settings.public_url.startswith("https://"), samesite="lax", path="/")


def same_origin(request: Request) -> bool:
    """CSRF guard for state-changing requests: a browser's Origin must be this site. No Origin = not a browser form."""
    origin = request.headers.get("origin")
    if origin is None:
        return True
    allowed = {str(request.base_url).rstrip("/"), settings.public_url.rstrip("/")}
    return origin.rstrip("/") in allowed


# --- email links ---------------------------------------------------------------------------------------------


def _send_link(db: Session, user: User, purpose: str) -> None:
    token = secrets.token_urlsafe(32)
    hours = VERIFY_HOURS if purpose == "verify" else RESET_HOURS
    db.add(EmailToken(token_hash=_digest(token), user_id=user.id, purpose=purpose,
                      expires_at=_now() + timedelta(hours=hours)))
    db.commit()
    link = f"{settings.public_url.rstrip('/')}/?{purpose}={token}"
    if purpose == "verify":
        subject = "Confirm your Traderz account"
        body = f"Open this link to confirm your email address (valid {hours} hours):\n\n{link}\n"
    else:
        subject = "Reset your Traderz password"
        body = (f"Open this link to choose a new password (valid {hours} hour):\n\n{link}\n\n"
                "If you did not ask for this, ignore this mail. Your password stays the same.")
    mailer.send(user.email, subject, body)


def _use_link(db: Session, token: str, purpose: str) -> User:
    row = db.get(EmailToken, _digest(token))
    if row is None or row.purpose != purpose or row.used_at is not None or _aware(row.expires_at) <= _now():
        raise HTTPException(400, "This link is invalid or has expired. Ask for a new one.")
    row.used_at = _now()
    user = db.get(User, row.user_id)
    if user is None:
        raise HTTPException(400, "This link is invalid or has expired. Ask for a new one.")
    return user


# --- routes --------------------------------------------------------------------------------------------------


class RegisterIn(BaseModel):
    email: str = Field(max_length=254)
    password: str = Field(min_length=12, max_length=128)
    accept_terms: bool


class LoginIn(BaseModel):
    email: str = Field(max_length=254)
    password: str = Field(max_length=128)


class EmailIn(BaseModel):
    email: str = Field(max_length=254)


class TokenIn(BaseModel):
    token: str = Field(max_length=128)


class ResetIn(TokenIn):
    password: str = Field(min_length=12, max_length=128)


CHECK_MAIL = {"detail": "Check your inbox: we sent you a link."}


@router.get("/me")
def me(request: Request) -> dict:
    if settings.auth_mode == "off":
        return {"auth_mode": "off"}
    user = user_for_token(request.cookies.get(COOKIE))
    if user is None:
        raise HTTPException(401, "Sign in to continue")
    return {"auth_mode": "on", "email": user.email, "role": user.role, "plan": user.plan,
            "limits": plans.as_dict(user.plan)}


@router.post("/register", status_code=202)
def register(body: RegisterIn, request: Request, db: Session = Depends(get_db)) -> dict:
    limiter.check(f"register:{_ip(request)}", 10, 3600)
    email = _email(body.email)
    if not body.accept_terms:
        raise HTTPException(422, "Accept the terms and the privacy policy to create an account")
    user = db.scalar(select(User).where(User.email == email))
    if user is None:
        user = User(email=email, password_hash=_hasher.hash(body.password))
        db.add(user)
        db.flush()
        for doc in ("terms", "privacy", "risk"):  # one checkbox: terms, privacy policy and risk notice
            db.add(Consent(user_id=user.id, document=doc, version=settings.terms_version))
        _send_link(db, user, "verify")
    elif user.email_verified_at is None:
        _send_link(db, user, "verify")
    else:
        mailer.send(email, "Your Traderz account",
                    "Someone tried to create an account with this address, but you already have one.\n"
                    f"Sign in at {settings.public_url} or reset your password there.")
    return CHECK_MAIL  # same answer whether or not the email exists


@router.post("/verify")
def verify(body: TokenIn, db: Session = Depends(get_db)) -> dict:
    user = _use_link(db, body.token, "verify")
    user.email_verified_at = user.email_verified_at or _now()
    db.commit()
    return {"detail": "Email confirmed. You can sign in now."}


@router.post("/login", status_code=204)
def login(body: LoginIn, request: Request, response: Response, db: Session = Depends(get_db)) -> None:
    email = body.email.strip().lower()
    limiter.check(f"login-ip:{_ip(request)}", 30, 900)
    limiter.check(f"login:{email}", 10, 900)
    user = db.scalar(select(User).where(User.email == email))
    if user is not None and not user.password_hash.startswith("$"):
        user = None  # an account without a password (the built-in owner) cannot sign in
    ok, new_hash = _hasher.verify_and_update(body.password, user.password_hash if user else _DUMMY_HASH)
    if user is None or not ok or user.disabled:
        raise HTTPException(401, "Wrong email or password")
    if new_hash:
        user.password_hash = new_hash
    if user.email_verified_at is None:
        _send_link(db, user, "verify")
        raise HTTPException(403, "Confirm your email first. We sent you a new link.")
    user.last_login_at = _now()
    user.role = "admin" if email in {e.strip().lower() for e in settings.admin_emails} else "user"
    _start_session(db, user, response)
    db.commit()


@router.post("/logout", status_code=204)
def logout(request: Request, response: Response, db: Session = Depends(get_db)) -> None:
    token = request.cookies.get(COOKIE)
    if token:
        db.execute(delete(AuthSession).where(AuthSession.token_hash == _digest(token)))
        db.commit()
    response.delete_cookie(COOKIE, path="/")


@router.post("/logout-all", status_code=204)
def logout_all(request: Request, response: Response, db: Session = Depends(get_db)) -> None:
    user = user_for_token(request.cookies.get(COOKIE))
    if user is None:
        raise HTTPException(401, "Sign in to continue")
    db.execute(delete(AuthSession).where(AuthSession.user_id == user.id))
    db.commit()
    response.delete_cookie(COOKIE, path="/")


@router.post("/reset-request", status_code=202)
def reset_request(body: EmailIn, request: Request, db: Session = Depends(get_db)) -> dict:
    email = _email(body.email)
    limiter.check(f"reset-ip:{_ip(request)}", 10, 3600)
    limiter.check(f"reset:{email}", 5, 3600)
    user = db.scalar(select(User).where(User.email == email))
    if user is not None and not user.disabled:
        _send_link(db, user, "reset")
    return CHECK_MAIL


@router.post("/reset")
def reset(body: ResetIn, db: Session = Depends(get_db)) -> dict:
    user = _use_link(db, body.token, "reset")
    user.password_hash = _hasher.hash(body.password)
    user.email_verified_at = user.email_verified_at or _now()  # the link proved the inbox
    db.execute(delete(AuthSession).where(AuthSession.user_id == user.id))  # sign out everywhere
    db.commit()
    return {"detail": "Password changed. Sign in with the new password."}


if settings.data_mode == "demo":

    @router.get("/dev-outbox", include_in_schema=False)
    def dev_outbox() -> list[dict]:
        """Demo mode only: mails that would have been sent, so e2e tests can open the links."""
        return list(mailer.outbox)
