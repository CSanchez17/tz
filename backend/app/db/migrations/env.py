"""Alembic environment. Runs from app.db.session.init_db() on startup; no alembic.ini needed."""

from alembic import context

from app.db.models import Base

connection = context.config.attributes["connection"]
context.configure(
    connection=connection,
    target_metadata=Base.metadata,
    render_as_batch=connection.dialect.name == "sqlite",  # SQLite can only change columns by copying the table
    compare_type=True,
)
with context.begin_transaction():
    context.run_migrations()
