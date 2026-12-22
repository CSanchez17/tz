"""market scans and the setups they find

Revision ID: 0007
Revises: 0006
Create Date: 2026-12-22 20:00:00
"""

import sqlalchemy as sa
from alembic import op

revision = '0007'
down_revision = '0006'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        'market_scans',
        sa.Column('day', sa.Date(), nullable=False),
        sa.Column('stocks', sa.Integer(), nullable=False),
        sa.Column('light', sa.Boolean(), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint('day'),
    )
    op.create_table(
        'setups',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('kind', sa.String(length=8), nullable=False),
        sa.Column('control', sa.Boolean(), nullable=False),
        sa.Column('symbol', sa.String(length=32), nullable=False),
        sa.Column('name', sa.String(length=120), nullable=False),
        sa.Column('day', sa.Date(), nullable=False),
        sa.Column('close', sa.Float(), nullable=False),
        sa.Column('level', sa.Float(), nullable=True),
        sa.Column('range_pct', sa.Float(), nullable=False),
        sa.Column('volume', sa.Float(), nullable=True),
        sa.Column('gap_pct', sa.Float(), nullable=True),
        sa.Column('light', sa.Boolean(), nullable=True),
        sa.Column('note', sa.String(length=300), nullable=True),
        sa.Column('spark', sa.JSON(), nullable=False),
        sa.Column('entry_day', sa.Date(), nullable=True),
        sa.Column('entry', sa.Float(), nullable=True),
        sa.Column('stop', sa.Float(), nullable=True),
        sa.Column('part_sold', sa.Boolean(), nullable=False),
        sa.Column('closed', sa.Boolean(), nullable=False),
        sa.Column('last_day', sa.Date(), nullable=True),
        sa.Column('result_pct', sa.Float(), nullable=True),
        sa.Column('result_r', sa.Float(), nullable=True),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('kind', 'control', 'symbol', 'day'),
    )


def downgrade() -> None:
    op.drop_table('setups')
    op.drop_table('market_scans')
