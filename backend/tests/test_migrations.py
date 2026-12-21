from alembic import command
from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext
from sqlalchemy import create_engine, inspect, text

from app.db.models import Base
from app.db.session import BASELINE, BASELINE_TABLES, alembic_config, migrate

HEAD = "0003"
ACCOUNT_TABLES = ("sessions", "email_tokens", "consents", "users")  # migration 0003


def test_migrations_build_exactly_the_models(tmp_path):
    engine = create_engine(f"sqlite:///{tmp_path / 'fresh.db'}")
    migrate(engine)
    with engine.connect() as conn:
        assert compare_metadata(MigrationContext.configure(conn), Base.metadata) == []
    migrate(engine)  # running it again on every start changes nothing


def test_database_from_before_migrations_keeps_its_data(tmp_path):
    engine = create_engine(f"sqlite:///{tmp_path / 'old.db'}")
    Base.metadata.create_all(engine)
    with engine.begin() as conn:
        conn.execute(text("DROP TABLE drawings"))  # a table that came later
        conn.execute(text("DROP TABLE price_bars"))  # a table from a later migration
        for table in ACCOUNT_TABLES:
            conn.execute(text(f"DROP TABLE {table}"))
        conn.execute(text("INSERT INTO watchlist_items (symbol, asset_class, name, position, added_at) "
                          "VALUES ('AAPL', 'STOCK', 'Apple', 0, '2026-12-01')"))
    migrate(engine)
    with engine.connect() as conn:
        assert conn.execute(text("SELECT symbol FROM watchlist_items")).scalars().all() == ["AAPL"]
        assert conn.execute(text("SELECT version_num FROM alembic_version")).scalar() == HEAD
    assert {"drawings", "price_bars", *ACCOUNT_TABLES} <= set(inspect(engine).get_table_names())


def test_baseline_table_list_matches_migration_0001(tmp_path):
    engine = create_engine(f"sqlite:///{tmp_path / 'base.db'}")
    with engine.begin() as conn:
        command.upgrade(alembic_config(conn), BASELINE)
    assert set(inspect(engine).get_table_names()) - {"alembic_version"} == set(BASELINE_TABLES)
