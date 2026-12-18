from datetime import datetime, timezone

from sqlalchemy import JSON, DateTime, Float, Integer, String, UniqueConstraint
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


def _now() -> datetime:
    return datetime.now(timezone.utc)


class Base(DeclarativeBase):
    pass


class SignalRecord(Base):
    """One row per evaluated closed bar and symbol (unique key = dedup)."""

    __tablename__ = "signals"
    __table_args__ = (UniqueConstraint("symbol", "timeframe", "bar_ts"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    symbol: Mapped[str] = mapped_column(String(32), index=True)
    asset_class: Mapped[str] = mapped_column(String(8))
    timeframe: Mapped[str] = mapped_column(String(8))
    bar_ts: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    # LONG | SHORT | NO_TRADE | BLOCKED | VETOED | REJECTED
    status: Mapped[str] = mapped_column(String(10), index=True)
    reasons: Mapped[list] = mapped_column(JSON, default=list)
    signal: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    risk: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    triage: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    audit: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    outcome: Mapped[str | None] = mapped_column(String(12), nullable=True)  # OPEN | NOT_FILLED | TP1 | SL
    outcome_r: Mapped[float | None] = mapped_column(Float, nullable=True)
    broker_order_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)

    def to_dict(self) -> dict:
        out = {c.name: getattr(self, c.name) for c in self.__table__.columns}
        for k in ("bar_ts", "created_at"):  # SQLite drops tzinfo; values are always UTC
            if out[k] is not None and out[k].tzinfo is None:
                out[k] = out[k].replace(tzinfo=timezone.utc)
        return out


class LlmUsage(Base):
    __tablename__ = "llm_usage"

    id: Mapped[int] = mapped_column(primary_key=True)
    model: Mapped[str] = mapped_column(String(64))
    input_tokens: Mapped[int] = mapped_column(Integer)
    output_tokens: Mapped[int] = mapped_column(Integer)
    cost_usd: Mapped[float] = mapped_column(Float)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


class WatchlistItem(Base):
    """A symbol the user follows. Seeded from the configured defaults; removing one keeps its signal/alert history."""

    __tablename__ = "watchlist_items"

    symbol: Mapped[str] = mapped_column(String(32), primary_key=True)
    asset_class: Mapped[str] = mapped_column(String(8))
    name: Mapped[str] = mapped_column(String(120))
    position: Mapped[int] = mapped_column(Integer, index=True)
    added_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


class StrategyAlert(Base):
    """A technical-analysis strategy changed state (BUY or SELL) on a closed daily bar."""

    __tablename__ = "strategy_alerts"
    __table_args__ = (UniqueConstraint("strategy", "symbol", "bar_ts"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    strategy: Mapped[str] = mapped_column(String(32))
    symbol: Mapped[str] = mapped_column(String(32), index=True)
    asset_class: Mapped[str] = mapped_column(String(8))
    bar_ts: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    action: Mapped[str] = mapped_column(String(4))  # BUY | SELL
    price: Mapped[float] = mapped_column(Float)
    guidance: Mapped[str] = mapped_column(String(400))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now, index=True)

    def to_dict(self) -> dict:
        out = {c.name: getattr(self, c.name) for c in self.__table__.columns}
        for k in ("bar_ts", "created_at"):
            if out[k] is not None and out[k].tzinfo is None:
                out[k] = out[k].replace(tzinfo=timezone.utc)
        return out
