from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext
from sqlalchemy import create_engine, inspect, text

from app.db.models import Base
from app.db.session import migrate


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
        conn.execute(text("INSERT INTO watchlist_items (symbol, asset_class, name, position, added_at) "
                          "VALUES ('AAPL', 'STOCK', 'Apple', 0, '2026-12-01')"))
    migrate(engine)
    with engine.connect() as conn:
        assert conn.execute(text("SELECT symbol FROM watchlist_items")).scalars().all() == ["AAPL"]
        assert conn.execute(text("SELECT version_num FROM alembic_version")).scalar() == "0001"
    assert "drawings" in inspect(engine).get_table_names()
