"""SQLAlchemy models. TODO Phase 3: signals, audits, outcomes tables."""

from sqlalchemy import JSON, DateTime, String, UniqueConstraint
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    pass


class Signal(Base):
    __tablename__ = "signals"
    __table_args__ = (UniqueConstraint("symbol", "timeframe", "bar_ts"),)  # dedup, replaces Redis

    id: Mapped[int] = mapped_column(primary_key=True)
    symbol: Mapped[str] = mapped_column(String(32))
    timeframe: Mapped[str] = mapped_column(String(8))
    bar_ts = mapped_column(DateTime(timezone=True))
    action: Mapped[str] = mapped_column(String(8))
    payload = mapped_column(JSON)  # TradeSignal + RiskDecision
    outcome: Mapped[str | None] = mapped_column(String(16), nullable=True)  # TP1 / TP2 / SL / EXPIRED
