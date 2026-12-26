"""Legal pages and the two consumer buttons of the sold edition (AUTH_MODE=on). Reachable without signing in.

- Imprint, terms, privacy policy and risk notice are DRAFTS (app/legal/*.md) until a lawyer has checked them.
- "Verträge hier kündigen" (§ 312k BGB): cancel a subscription without signing in.
- "Vertrag widerrufen" (§ 356a BGB): withdraw from a contract within the 14-day period.

Each notice is stored, confirmed on the page (the person can save it) and by email, with the time it was received.
No payments run yet, so a notice changes no plan by itself: admins see it in the Users tab.
"""

from datetime import date, datetime, timezone
from pathlib import Path
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field, model_validator
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.auth import EMAIL_RE, limiter
from app.config import settings
from app.db.models import ContractNotice, User
from app.db.session import get_db
from app.services import mailer

PAGES = {"imprint": "Imprint", "terms": "Terms of use", "privacy": "Privacy policy", "risk": "Risk notice"}
DRAFT = "Draft, not yet checked by a lawyer."
_DIR = Path(__file__).with_name("legal")

router = APIRouter(prefix="/api/legal", tags=["legal"])


def _sold_edition() -> None:
    if settings.auth_mode != "on":
        raise HTTPException(404, "Only in the edition with accounts (AUTH_MODE=on)")


@router.get("/page/{name}")
def page(name: str) -> dict:
    if name not in PAGES:
        raise HTTPException(404, "no such page")
    text = (_DIR / f"{name}.md").read_text(encoding="utf-8")
    fill = {"{name}": settings.legal_name or "[operator name]", "{address}": settings.legal_address or "[address]",
            "{email}": settings.legal_email or "[email]", "{public_url}": settings.public_url}
    for key, value in fill.items():
        text = text.replace(key, value)
    return {"name": name, "title": PAGES[name], "draft": DRAFT, "markdown": text}


class NoticeIn(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    email: str = Field(max_length=254)
    contract: str = Field(min_length=2, max_length=200)  # e.g. "Traderz Pro, monthly"


class CancelIn(NoticeIn):
    cancel_type: Literal["ordinary", "extraordinary"] = "ordinary"
    reason: str | None = Field(None, max_length=500)
    effective: date | None = None  # empty: at the earliest possible date

    @model_validator(mode="after")
    def reason_for_extraordinary(self):
        if self.cancel_type == "extraordinary" and not (self.reason or "").strip():
            raise ValueError("Give the reason for an extraordinary cancellation")
        return self


def _store(db: Session, request: Request, kind: str, body: NoticeIn, **extra) -> ContractNotice:
    _sold_edition()
    limiter.check(f"notice:{request.client.host if request.client else '?'}", 10, 3600)
    email = body.email.strip().lower()
    if not EMAIL_RE.match(email):
        raise HTTPException(422, "Enter a valid email address for the confirmation")
    user_id = db.scalar(select(User.id).where(User.email == email))
    notice = ContractNotice(kind=kind, user_id=user_id, name=body.name.strip(), email=email,
                            contract=body.contract.strip(), received_at=datetime.now(timezone.utc), **extra)
    db.add(notice)
    db.commit()
    return notice


def _receipt(n: ContractNotice) -> dict:
    received = n.received_at if n.received_at.tzinfo else n.received_at.replace(tzinfo=timezone.utc)
    stamp = received.strftime("%Y-%m-%d %H:%M:%S UTC")
    if n.kind == "cancel":
        title = "Confirmation of your cancellation"
        lines = [f"Cancellation received: {stamp}", f"Name: {n.name}", f"Contract: {n.contract}",
                 f"Type: {'extraordinary' if n.cancel_type == 'extraordinary' else 'ordinary'} cancellation"]
        if n.reason:
            lines.append(f"Reason: {n.reason}")
        lines.append(f"Ends: {n.effective if n.effective != 'earliest' else 'at the earliest possible date'}")
    else:
        title = "Confirmation of your withdrawal"
        lines = [f"Withdrawal received: {stamp}", f"Name: {n.name}", f"Contract: {n.contract}"]
    lines += [f"Confirmation sent to: {n.email}", f"Reference: {n.kind.upper()}-{n.id}"]
    text = "\n".join([title, "", *lines, "", f"Traderz · {settings.legal_name or settings.public_url}"])
    return {"id": n.id, "kind": n.kind, "received_at": received.isoformat(), "title": title, "text": text}


def _confirm(n: ContractNotice) -> dict:
    receipt = _receipt(n)
    mailer.send(n.email, receipt["title"], receipt["text"])
    return receipt


@router.post("/cancel", status_code=201)
def cancel(body: CancelIn, request: Request, db: Session = Depends(get_db)) -> dict:
    """§ 312k BGB: works without signing in. The confirmation is shown at once and mailed."""
    n = _store(db, request, "cancel", body, cancel_type=body.cancel_type,
               reason=(body.reason or "").strip() or None,
               effective=body.effective.isoformat() if body.effective else "earliest")
    return _confirm(n)


@router.post("/withdraw", status_code=201)
def withdraw(body: NoticeIn, request: Request, db: Session = Depends(get_db)) -> dict:
    """§ 356a BGB: withdrawal within the 14-day period. The confirmation is shown at once and mailed."""
    return _confirm(_store(db, request, "withdraw", body))
