"""per-user data: watchlist, positions, targets, drawings and position alerts belong to a user

Existing rows go to the built-in owner account (the single-user install), which this migration creates.

Revision ID: 0004
Revises: 0003
Create Date: 2026-12-22 10:45:00
"""

from datetime import datetime, timezone

import sqlalchemy as sa
from alembic import op

revision = '0004'
down_revision = '0003'
branch_labels = None
depends_on = None

OWNER_EMAIL = "owner@localhost"
PERSONAL_ALERTS = ("STOP", "TARGET", "EARNINGS", "GAP", "REBALANCE")  # alerts about a user's own holdings

users = sa.table('users', sa.column('id', sa.Integer), sa.column('email', sa.String),
                 sa.column('password_hash', sa.String), sa.column('email_verified_at', sa.DateTime(timezone=True)),
                 sa.column('role', sa.String), sa.column('plan', sa.String), sa.column('disabled', sa.Boolean),
                 sa.column('created_at', sa.DateTime(timezone=True)))


def _owner_id(conn) -> int:
    owner = conn.execute(sa.select(users.c.id).where(users.c.email == OWNER_EMAIL)).scalar()
    if owner is None:
        now = datetime.now(timezone.utc)
        conn.execute(users.insert().values(email=OWNER_EMAIL, password_hash="!", email_verified_at=now, role="admin",
                                           plan="premium", disabled=False, created_at=now))
        owner = conn.execute(sa.select(users.c.id).where(users.c.email == OWNER_EMAIL)).scalar()
    return owner


def _rebuild_with_user_pk(conn, table: str, columns: list[sa.Column], owner: int, indexes: dict[str, list[str]]) -> None:
    """Swap the primary key `symbol` for (user_id, symbol). The tables are small: rows are read, the table is
    recreated and the rows are written back with the owner's id."""
    old = sa.Table(table, sa.MetaData(), autoload_with=conn)  # reflected, so dates come back as datetimes
    rows = [dict(r._mapping) for r in conn.execute(sa.select(old))]
    for name in indexes:
        op.drop_index(name, table_name=table)
    op.drop_table(table)
    new = op.create_table(
        table,
        sa.Column('user_id', sa.Integer(), nullable=False),
        *columns,
        sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('user_id', 'symbol'),
    )
    for name, cols in indexes.items():
        op.create_index(name, table, cols, unique=False)
    if rows:
        op.bulk_insert(new, [r | {"user_id": owner} for r in rows])


def _add_user_column(table: str, owner: int | None, nullable: bool, where: str = "") -> None:
    with op.batch_alter_table(table) as b:
        b.add_column(sa.Column('user_id', sa.Integer(), nullable=True))
    if owner is not None:
        op.execute(f"UPDATE {table} SET user_id = {int(owner)}{where}")
    with op.batch_alter_table(table) as b:
        if not nullable:
            b.alter_column('user_id', existing_type=sa.Integer(), nullable=False)
        b.create_foreign_key(f'fk_{table}_user_id_users', 'users', ['user_id'], ['id'], ondelete='CASCADE')
        b.create_index(f'ix_{table}_user_id', ['user_id'], unique=False)


def upgrade() -> None:
    conn = op.get_bind()
    owner = _owner_id(conn)
    _rebuild_with_user_pk(conn, 'watchlist_items', [
        sa.Column('symbol', sa.String(length=32), nullable=False),
        sa.Column('asset_class', sa.String(length=8), nullable=False),
        sa.Column('name', sa.String(length=120), nullable=False),
        sa.Column('position', sa.Integer(), nullable=False),
        sa.Column('added_at', sa.DateTime(timezone=True), nullable=False),
    ], owner, {'ix_watchlist_items_position': ['position']})
    _rebuild_with_user_pk(conn, 'target_weights', [
        sa.Column('symbol', sa.String(length=32), nullable=False),
        sa.Column('weight_pct', sa.Float(), nullable=False),
    ], owner, {})
    _add_user_column('positions', owner, nullable=False)
    _add_user_column('drawings', owner, nullable=False)
    kinds = ", ".join(f"'{k}'" for k in PERSONAL_ALERTS)
    _add_user_column('smart_alerts', owner, nullable=True, where=f" WHERE kind IN ({kinds})")


def downgrade() -> None:
    raise NotImplementedError("per-user data cannot be merged back into one shared list")
