from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.db.models import Base
from app.services.smart_alerts import verdict_changes


def row(action: str, day: str) -> dict:
    return {"symbol": "AAPL", "bar_ts": f"{day}T00:00:00Z",
            "verdict": {"action": action, "headline": "Headline", "detail": "Detail."}}


def test_alerts_once_when_what_to_do_changes():
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    with Session(engine) as db:
        assert verdict_changes(db, [row("WAIT", "2026-12-14")]) == []  # first sight only stores the state
        assert verdict_changes(db, [row("WAIT", "2026-12-15")]) == []  # unchanged
        new = verdict_changes(db, [row("BUY / HOLD", "2026-12-16")])
        assert [a.title for a in new] == ["AAPL: WAIT → BUY / HOLD"] and new[0].severity == "action"
        assert verdict_changes(db, [row("BUY / HOLD", "2026-12-16")]) == []  # no repeat on the same bar
        assert [a.title for a in verdict_changes(db, [row("HOLD", "2026-12-17")])] == ["AAPL: BUY / HOLD → HOLD"]
