from alembic import command
from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext
from sqlalchemy import create_engine, inspect, text

import pytest

from app.db.models import OWNER_EMAIL, Base
from app.db.session import BASELINE, BASELINE_TABLES, alembic_config, migrate

HEAD = "0016"
ACCOUNT_TABLES = ("sessions", "email_tokens", "consents", "users")  # migration 0003


def test_migrations_build_exactly_the_models(tmp_path):
    engine = create_engine(f"sqlite:///{tmp_path / 'fresh.db'}")
    migrate(engine)
    with engine.connect() as conn:
        assert compare_metadata(MigrationContext.configure(conn), Base.metadata) == []
    migrate(engine)  # running it again on every start changes nothing


def _pre_migration_db(path):
    """A database as the app made it before migrations existed: the baseline tables, no alembic_version."""
    engine = create_engine(f"sqlite:///{path}")
    with engine.begin() as conn:
        command.upgrade(alembic_config(conn), BASELINE)
        conn.execute(text("DROP TABLE alembic_version"))
    return engine


def test_database_from_before_migrations_keeps_its_data(tmp_path):
    engine = _pre_migration_db(tmp_path / "old.db")
    with engine.begin() as conn:
        conn.execute(text("INSERT INTO watchlist_items (symbol, asset_class, name, position, added_at) "
                          "VALUES ('AAPL', 'STOCK', 'Apple', 0, '2026-12-01')"))
        conn.execute(text("INSERT INTO positions (symbol, quantity, entry_price, note, created_at) "
                          "VALUES ('AAPL', 2, 150, '', '2026-12-01')"))
    migrate(engine)
    with engine.connect() as conn:
        owner = conn.execute(text("SELECT id FROM users WHERE email = :e"), {"e": OWNER_EMAIL}).scalar()
        assert conn.execute(text("SELECT user_id, symbol FROM watchlist_items")).all() == [(owner, "AAPL")]
        assert conn.execute(text("SELECT user_id FROM positions")).scalars().all() == [owner]
        assert conn.execute(text("SELECT version_num FROM alembic_version")).scalar() == HEAD
    assert {"price_bars", *ACCOUNT_TABLES} <= set(inspect(engine).get_table_names())


def test_database_from_before_migrations_missing_a_baseline_table_is_refused(tmp_path):
    engine = _pre_migration_db(tmp_path / "older.db")
    with engine.begin() as conn:
        conn.execute(text("DROP TABLE drawings"))
    with pytest.raises(RuntimeError, match="drawings"):
        migrate(engine)


def test_baseline_table_list_matches_migration_0001(tmp_path):
    engine = create_engine(f"sqlite:///{tmp_path / 'base.db'}")
    with engine.begin() as conn:
        command.upgrade(alembic_config(conn), BASELINE)
    assert set(inspect(engine).get_table_names()) - {"alembic_version"} == set(BASELINE_TABLES)


def test_simulated_accounts_become_the_daily_record(tmp_path):
    engine = create_engine(f"sqlite:///{tmp_path / 'sim.db'}")
    with engine.begin() as conn:
        command.upgrade(alembic_config(conn), "0014")
        conn.execute(text("INSERT INTO sim_accounts VALUES ('AAPL', 'STOCK', '2026-12-23 15:35:01', 341, 0, 2.9, '2026-12-22', 340)"))
        conn.execute(text("INSERT INTO sim_trades (symbol, side, at, price, shares, amount, reason) "
                          "VALUES ('AAPL', 'BUY', '2026-12-23 15:35:01', 341, 2.9, 1000, 'why')"))
    migrate(engine)
    with engine.connect() as conn:
        assert conn.execute(text("SELECT symbol, holding, start_price, shares, started_at FROM sim_accounts")).all() == [
            ("AAPL", "daily", 341, 2.9, "2026-12-23 15:35:01.000000")]
        assert conn.execute(text("SELECT holding, amount FROM sim_trades")).all() == [("daily", 1000)]
