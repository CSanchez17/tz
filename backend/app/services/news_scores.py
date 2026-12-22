"""News score on trial: once a day the headlines of each asset are counted and saved, to test after at least six months
whether they say anything about later prices. Nothing in the app uses the score.

The headlines are saved with the counts, so that a better way of scoring can still be tested on them later."""

from datetime import datetime, timedelta, timezone

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.agents import news_check
from app.config import AssetClass, settings, symbol_info
from app.db.models import NewsScore
from app.services import news_provider


def record(db: Session, symbol: str, asset_class: AssetClass) -> None:
    """Save today's score at the first scan of the day (UTC): headlines of the last 24 hours."""
    now = settings.demo_now or datetime.now(timezone.utc)
    if db.get(NewsScore, (symbol, now.date())):
        return
    name = symbol_info(symbol, asset_class)["name"]
    titles = [
        n["headline"] for n in news_provider.headlines(symbol, fresh=True)
        if n["headline"] and n["datetime"]
        and timedelta(0) <= now - datetime.fromisoformat(n["datetime"].replace("Z", "+00:00")) <= timedelta(days=1)
    ]
    kinds = [t["kind"] for h in titles if (t := news_check.tag(h, symbol, name))]
    good, warnings = kinds.count("good"), kinds.count("warning")
    db.add(NewsScore(symbol=symbol, day=now.date(), headlines=titles, good=good, warnings=warnings, hype=kinds.count("hype"),
                     score=(good - warnings) / len(titles) if titles else None, created_at=now))
    try:
        db.commit()
    except IntegrityError:  # another scan saved it meanwhile
        db.rollback()


def progress(db: Session) -> dict:
    days, first = db.execute(select(func.count(NewsScore.day.distinct()), func.min(NewsScore.day))).one()
    return {"days": days, "since": first and first.isoformat()}
