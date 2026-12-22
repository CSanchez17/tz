from collections.abc import Iterator
from pathlib import Path

from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, inspect
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.config import settings
from app.db.models import Base

_kwargs: dict = {}
if settings.database_url.startswith("sqlite"):
    _kwargs["connect_args"] = {"check_same_thread": False}
    if settings.database_url in ("sqlite://", "sqlite:///:memory:"):
        _kwargs["poolclass"] = StaticPool  # one shared in-memory DB (e2e tests)

engine = create_engine(settings.database_url, **_kwargs)
SessionLocal = sessionmaker(engine, expire_on_commit=False)

BASELINE = "0001"
BASELINE_TABLES = ("drawings", "llm_usage", "positions", "signals", "smart_alerts", "strategy_alerts",
                   "target_weights", "verdict_state", "watchlist_items")  # what migration 0001 creates


def alembic_config(connection) -> Config:
    cfg = Config()
    cfg.set_main_option("script_location", str(Path(__file__).with_name("migrations")))
    cfg.attributes["connection"] = connection
    return cfg


def migrate(bind=engine) -> None:
    """Bring the schema to the latest migration. Data is kept.

    Databases made before migrations existed (tables created directly from the models) are marked as being
    at the baseline first, so only later migrations run on them. They must hold every baseline table: the current
    models no longer match the baseline, so a missing one cannot be created from them.
    """
    with bind.begin() as conn:
        cfg = alembic_config(conn)
        tables = set(inspect(conn).get_table_names())
        if "alembic_version" not in tables and tables & set(Base.metadata.tables):
            missing = set(BASELINE_TABLES) - tables
            if missing:
                raise RuntimeError(f"database from before migrations lacks {sorted(missing)}: start the app once "
                                   "on a version from 2026-12-20 (bcc55ed) to add them, then upgrade")
            command.stamp(cfg, BASELINE)
        command.upgrade(cfg, "head")


def init_db() -> None:
    migrate()


def get_db() -> Iterator[Session]:
    with SessionLocal() as db:
        yield db
