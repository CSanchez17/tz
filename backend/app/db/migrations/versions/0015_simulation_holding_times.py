"""simulated accounts per holding time; the existing ones become the daily record

Revision ID: 0015
Revises: 0014
Create Date: 2026-12-24 17:00:00
"""

import sqlalchemy as sa
from alembic import op

revision = '0015'
down_revision = '0014'
branch_labels = None
depends_on = None


def _rebuild_accounts(rows: list[dict], key: list[str], extra: list[sa.Column]) -> None:
    """A new primary key needs a new table (SQLite cannot change one); all rows are written back."""
    op.drop_table('sim_accounts')
    new = op.create_table(
        'sim_accounts',
        sa.Column('symbol', sa.String(length=32), nullable=False),
        *extra,
        sa.Column('asset_class', sa.String(length=8), nullable=False),
        sa.Column('started_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('start_price', sa.Float(), nullable=False),
        sa.Column('cash', sa.Float(), nullable=False),
        sa.Column('shares', sa.Float(), nullable=False),
        sa.Column('ref_day', sa.Date(), nullable=False),
        sa.Column('ref_close', sa.Float(), nullable=False),
        sa.PrimaryKeyConstraint(*key),
    )
    if rows:
        op.bulk_insert(new, rows)


def _accounts() -> list[dict]:
    conn = op.get_bind()
    old = sa.Table('sim_accounts', sa.MetaData(), autoload_with=conn)
    return [dict(r._mapping) for r in conn.execute(sa.select(old))]


def upgrade() -> None:
    rows = [r | {'holding': 'daily'} for r in _accounts()]
    _rebuild_accounts(rows, ['symbol', 'holding'], [sa.Column('holding', sa.String(length=8), nullable=False)])
    with op.batch_alter_table('sim_trades') as b:
        b.add_column(sa.Column('holding', sa.String(length=8), nullable=True))
    op.execute("UPDATE sim_trades SET holding = 'daily'")
    with op.batch_alter_table('sim_trades') as b:
        b.alter_column('holding', existing_type=sa.String(length=8), nullable=False)


def downgrade() -> None:
    rows = [{k: v for k, v in r.items() if k != 'holding'} for r in _accounts() if r['holding'] == 'daily']
    _rebuild_accounts(rows, ['symbol'], [])
    op.execute("DELETE FROM sim_trades WHERE holding != 'daily'")
    with op.batch_alter_table('sim_trades') as b:
        b.drop_column('holding')
