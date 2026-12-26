from datetime import date, datetime, timezone

from sqlalchemy import JSON, Boolean, Date, DateTime, Float, ForeignKey, Integer, String, Text, UniqueConstraint, false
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
    outcome: Mapped[str | None] = mapped_column(String(12), nullable=True)  # OPEN | NOT_FILLED | SL | TP1 (half at TP1, half at entry) | TP2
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


OWNER_EMAIL = "owner@localhost"  # the built-in account of the single-user install (AUTH_MODE=off); cannot sign in


class WatchlistItem(Base):
    """A symbol a user follows. Seeded from the configured defaults; removing one keeps its signal/alert history."""

    __tablename__ = "watchlist_items"

    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    symbol: Mapped[str] = mapped_column(String(32), primary_key=True)
    asset_class: Mapped[str] = mapped_column(String(8))
    name: Mapped[str] = mapped_column(String(120))
    position: Mapped[int] = mapped_column(Integer, index=True)
    holding: Mapped[str | None] = mapped_column(String(8))  # daily | monthly | long; None = not chosen, like daily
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
    action: Mapped[str] = mapped_column(String(4))  # BUY | SELL | SIZE (new share of an open trade)
    price: Mapped[float] = mapped_column(Float)
    share: Mapped[float | None] = mapped_column(Float)  # part of the planned amount owned from here on; None = all of it
    guidance: Mapped[str] = mapped_column(String(400))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now, index=True)

    def to_dict(self) -> dict:
        out = {c.name: getattr(self, c.name) for c in self.__table__.columns}
        for k in ("bar_ts", "created_at"):
            if out[k] is not None and out[k].tzinfo is None:
                out[k] = out[k].replace(tzinfo=timezone.utc)
        return out


class Position(Base):
    """A holding the user entered by hand: what they own and at what price. Local record only, no broker sync."""

    __tablename__ = "positions"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    symbol: Mapped[str] = mapped_column(String(32), index=True)
    quantity: Mapped[float] = mapped_column(Float)
    entry_price: Mapped[float] = mapped_column(Float)
    opened_at: Mapped[date | None] = mapped_column(Date, nullable=True)
    note: Mapped[str] = mapped_column(String(200), default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "symbol": self.symbol,
            "quantity": self.quantity,
            "entry_price": self.entry_price,
            "opened_at": self.opened_at.isoformat() if self.opened_at else None,
            "note": self.note,
        }


class SmartAlert(Base):
    """Position, verdict and calendar alerts. `key` deduplicates: one alert per position/symbol/event and day.

    `user_id` is set for alerts about one user's holdings; None = market alerts for everyone following `symbol`
    (or everyone, when `symbol` is None too)."""

    __tablename__ = "smart_alerts"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=True, index=True)
    key: Mapped[str] = mapped_column(String(96), unique=True)
    kind: Mapped[str] = mapped_column(String(16))  # STOP | TARGET | VERDICT | EARNINGS | GAP | EVENT
    severity: Mapped[str] = mapped_column(String(8))  # action | warn | info
    symbol: Mapped[str | None] = mapped_column(String(32), nullable=True, index=True)
    title: Mapped[str] = mapped_column(String(160))
    body: Mapped[str] = mapped_column(String(600))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now, index=True)

    def to_dict(self) -> dict:
        out = {c.name: getattr(self, c.name) for c in self.__table__.columns}
        if out["created_at"] is not None and out["created_at"].tzinfo is None:
            out["created_at"] = out["created_at"].replace(tzinfo=timezone.utc)
        return out


class VerdictState(Base):
    """Last "What to do now" per symbol, to alert when it changes."""

    __tablename__ = "verdict_state"

    symbol: Mapped[str] = mapped_column(String(32), primary_key=True)
    action: Mapped[str] = mapped_column(String(16))
    bar_ts: Mapped[str] = mapped_column(String(40))


class TargetWeight(Base):
    """Target share of the portfolio for one symbol, in percent (rebalancing bands)."""

    __tablename__ = "target_weights"

    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    symbol: Mapped[str] = mapped_column(String(32), primary_key=True)
    weight_pct: Mapped[float] = mapped_column(Float)


class Drawing(Base):
    """A line the user drew on a chart. Points are UTC epoch seconds and prices in the symbol's own currency.

    `timeframe` is None for horizontal lines (a price level shows on every timeframe), else the chart it was drawn on.
    """

    __tablename__ = "drawings"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    symbol: Mapped[str] = mapped_column(String(32), index=True)
    timeframe: Mapped[str | None] = mapped_column(String(8), nullable=True)
    kind: Mapped[str] = mapped_column(String(8))  # hline | ray | vline | trend
    points: Mapped[list] = mapped_column(JSON)
    color: Mapped[str] = mapped_column(String(9))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)

    def to_dict(self) -> dict:
        return {"id": self.id, "symbol": self.symbol, "timeframe": self.timeframe, "kind": self.kind,
                "points": self.points, "color": self.color}


class NewsMark(Base):
    """A headline the user marked by hand for one asset. It replaces the mark of the word rules for this user."""

    __tablename__ = "news_marks"

    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    symbol: Mapped[str] = mapped_column(String(32), primary_key=True)
    headline: Mapped[str] = mapped_column(String(500), primary_key=True)
    mark: Mapped[str] = mapped_column(String(8))  # good | bad | neutral
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


class ArchivedNews(Base):
    """A headline of a watched asset, kept because the news sources only give the last days."""

    __tablename__ = "news_archive"

    symbol: Mapped[str] = mapped_column(String(32), primary_key=True)
    headline: Mapped[str] = mapped_column(String(500), primary_key=True)
    source: Mapped[str | None] = mapped_column(String(100), nullable=True)
    url: Mapped[str | None] = mapped_column(Text, nullable=True)
    published_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class FilingText(Base):
    """The text of one item of an SEC filing (8-K). Filings never change, so each is downloaded once."""

    __tablename__ = "filing_texts"

    url: Mapped[str] = mapped_column(String(300), primary_key=True)
    item: Mapped[str] = mapped_column(String(8), primary_key=True)
    text: Mapped[str] = mapped_column(Text)


class PriceBar(Base):
    """A closed OHLCV bar from the market data source, kept so later reads only fetch bars after the last one.

    `ts` is the bar's open time in UTC.
    """

    __tablename__ = "price_bars"

    symbol: Mapped[str] = mapped_column(String(32), primary_key=True)
    timeframe: Mapped[str] = mapped_column(String(8), primary_key=True)
    ts: Mapped[datetime] = mapped_column(DateTime(timezone=True), primary_key=True)
    open: Mapped[float] = mapped_column(Float)
    high: Mapped[float] = mapped_column(Float)
    low: Mapped[float] = mapped_column(Float)
    close: Mapped[float] = mapped_column(Float)
    volume: Mapped[float] = mapped_column(Float)


class User(Base):
    """An account of the multi-user edition (AUTH_MODE=on). Email is stored lower-case."""

    __tablename__ = "users"

    id: Mapped[int] = mapped_column(primary_key=True)
    email: Mapped[str] = mapped_column(String(254), unique=True)
    password_hash: Mapped[str] = mapped_column(String(255))
    email_verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    role: Mapped[str] = mapped_column(String(8), default="user")  # user | admin
    plan: Mapped[str] = mapped_column(String(8), default="free")  # free | pro | premium
    disabled: Mapped[bool] = mapped_column(Boolean, default=False)
    auto_trade: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false())  # the app trades the practice account
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    last_login_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class AuthSession(Base):
    """A signed-in browser. Only the SHA-256 of the cookie value is stored."""

    __tablename__ = "sessions"

    token_hash: Mapped[str] = mapped_column(String(64), primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class EmailToken(Base):
    """One-time link sent by email: verify the address or reset the password. Only its SHA-256 is stored."""

    __tablename__ = "email_tokens"

    token_hash: Mapped[str] = mapped_column(String(64), primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    purpose: Mapped[str] = mapped_column(String(8))  # verify | reset
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class Consent(Base):
    """A document version the user accepted (terms, privacy policy), with the time."""

    __tablename__ = "consents"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    document: Mapped[str] = mapped_column(String(24))  # terms | privacy
    version: Mapped[str] = mapped_column(String(32))
    accepted_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


class NewsScore(Base):
    """On trial: the tone of one asset's headlines on one day, saved to test it later. Nothing in the app uses it."""

    __tablename__ = "news_scores"

    symbol: Mapped[str] = mapped_column(String(32), primary_key=True)
    day: Mapped[date] = mapped_column(Date, primary_key=True)
    score: Mapped[float | None] = mapped_column(Float, nullable=True)  # -1 (all warnings) to 1 (all good); None: no headlines
    good: Mapped[int] = mapped_column(Integer)
    warnings: Mapped[int] = mapped_column(Integer)
    hype: Mapped[int] = mapped_column(Integer)
    headlines: Mapped[list] = mapped_column(JSON)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


class MarketScan(Base):
    """A trading day whose US stocks were searched for setups. `light`: the 10/20-day market light was green."""

    __tablename__ = "market_scans"

    day: Mapped[date] = mapped_column(Date, primary_key=True)
    stocks: Mapped[int] = mapped_column(Integer)
    light: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


class Setup(Base):
    """A setup on trial and its pretend trade (core/setups.py). `control` marks a random stock of the same day, kept
    to compare. A base is a stock that has not broken out yet: no trade, and replaced on every scan."""

    __tablename__ = "setups"
    __table_args__ = (UniqueConstraint("kind", "control", "symbol", "day"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    kind: Mapped[str] = mapped_column(String(8))  # base | breakout | pivot
    control: Mapped[bool] = mapped_column(Boolean, default=False)
    symbol: Mapped[str] = mapped_column(String(32))
    name: Mapped[str] = mapped_column(String(120))
    day: Mapped[date] = mapped_column(Date)  # the close on which it was found
    close: Mapped[float] = mapped_column(Float)
    level: Mapped[float | None] = mapped_column(Float, nullable=True)  # high of the base
    range_pct: Mapped[float] = mapped_column(Float)  # usual distance from low to high in a day
    volume: Mapped[float | None] = mapped_column(Float, nullable=True)  # times the 50-day average
    gap_pct: Mapped[float | None] = mapped_column(Float, nullable=True)
    light: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    note: Mapped[str | None] = mapped_column(String(300), nullable=True)
    spark: Mapped[list] = mapped_column(JSON, default=list)
    # the pretend trade, bought at the next open
    entry_day: Mapped[date | None] = mapped_column(Date, nullable=True)
    entry: Mapped[float | None] = mapped_column(Float, nullable=True)
    stop: Mapped[float | None] = mapped_column(Float, nullable=True)  # current stop
    part_sold: Mapped[bool] = mapped_column(Boolean, default=False)
    closed: Mapped[bool] = mapped_column(Boolean, default=False)
    last_day: Mapped[date | None] = mapped_column(Date, nullable=True)  # sold on, or latest price
    result_pct: Mapped[float | None] = mapped_column(Float, nullable=True)
    result_r: Mapped[float | None] = mapped_column(Float, nullable=True)  # result as a multiple of the amount risked

    def to_dict(self) -> dict:
        out = {c.name: getattr(self, c.name) for c in self.__table__.columns}
        return {k: v.isoformat() if isinstance(v, date) else v for k, v in out.items()}


class ModelPortfolioDay(Base):
    """Pretend money in a model portfolio (core/model_portfolios.py) and the share of each fund after a close."""

    __tablename__ = "model_portfolio_days"

    portfolio: Mapped[str] = mapped_column(String(20), primary_key=True)
    day: Mapped[date] = mapped_column(Date, primary_key=True)
    value: Mapped[float] = mapped_column(Float)
    weights: Mapped[dict] = mapped_column(JSON)


class SimAccount(Base):
    """Pretend account of one asset and holding time (services/simulation.py)."""

    __tablename__ = "sim_accounts"

    symbol: Mapped[str] = mapped_column(String(32), primary_key=True)
    holding: Mapped[str] = mapped_column(String(8), primary_key=True)  # daily | monthly | long
    asset_class: Mapped[str] = mapped_column(String(8))
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    start_price: Mapped[float] = mapped_column(Float)
    cash: Mapped[float] = mapped_column(Float)
    shares: Mapped[float] = mapped_column(Float)
    # a daily close as last seen, to notice when the source re-bases its prices after a split
    ref_day: Mapped[date] = mapped_column(Date)
    ref_close: Mapped[float] = mapped_column(Float)


class SimTrade(Base):
    __tablename__ = "sim_trades"

    id: Mapped[int] = mapped_column(primary_key=True)
    symbol: Mapped[str] = mapped_column(String(32))
    holding: Mapped[str] = mapped_column(String(8))
    side: Mapped[str] = mapped_column(String(4))  # BUY | SELL
    at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    price: Mapped[float] = mapped_column(Float)
    shares: Mapped[float] = mapped_column(Float)
    amount: Mapped[float] = mapped_column(Float)  # money paid or received, costs included
    reason: Mapped[str] = mapped_column(String(160))


class PracticeTrade(Base):
    """A pretend trade in the user's practice account (services/practice.py)."""

    __tablename__ = "practice_trades"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    symbol: Mapped[str] = mapped_column(String(32))
    asset_class: Mapped[str] = mapped_column(String(8))
    side: Mapped[str] = mapped_column(String(4))  # BUY | SELL
    at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    price: Mapped[float] = mapped_column(Float)  # in the currency of the symbol
    shares: Mapped[float] = mapped_column(Float)
    amount: Mapped[float] = mapped_column(Float)  # base currency paid or received, costs included
    reason: Mapped[str | None] = mapped_column(String(160))  # why the app made it; None = made by hand
    # the latest daily close at that time, to notice when the source re-bases its prices after a split
    ref_day: Mapped[date] = mapped_column(Date)
    ref_close: Mapped[float] = mapped_column(Float)

    def to_dict(self) -> dict:
        at = self.at if self.at.tzinfo else self.at.replace(tzinfo=timezone.utc)  # SQLite drops the time zone
        return {"id": self.id, "symbol": self.symbol, "side": self.side, "at": at.isoformat(), "price": self.price,
                "amount": round(self.amount, 2), "reason": self.reason}


class ContractNotice(Base):
    """A cancellation (§ 312k BGB) or withdrawal (§ 356a BGB) sent with the buttons in the footer.

    Kept as proof of what was received and when, also after the account is deleted, so `user_id` is a plain
    reference (matched by email, None when no account has that address)."""

    __tablename__ = "contract_notices"

    id: Mapped[int] = mapped_column(primary_key=True)
    kind: Mapped[str] = mapped_column(String(8))  # cancel | withdraw
    user_id: Mapped[int | None] = mapped_column(Integer, nullable=True, index=True)
    name: Mapped[str] = mapped_column(String(120))
    email: Mapped[str] = mapped_column(String(254))
    contract: Mapped[str] = mapped_column(String(200))
    cancel_type: Mapped[str | None] = mapped_column(String(16), nullable=True)  # ordinary | extraordinary
    reason: Mapped[str | None] = mapped_column(String(500), nullable=True)  # for an extraordinary cancellation
    effective: Mapped[str | None] = mapped_column(String(32), nullable=True)  # a date or "earliest possible"
    received_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
