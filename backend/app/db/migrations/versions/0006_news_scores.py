"""daily news score per symbol

Revision ID: 0006
Revises: 0005
Create Date: 2026-12-22 17:00:00
"""

import sqlalchemy as sa
from alembic import op

revision = '0006'
down_revision = '0005'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        'news_scores',
        sa.Column('symbol', sa.String(length=32), nullable=False),
        sa.Column('day', sa.Date(), nullable=False),
        sa.Column('score', sa.Float(), nullable=True),
        sa.Column('good', sa.Integer(), nullable=False),
        sa.Column('warnings', sa.Integer(), nullable=False),
        sa.Column('hype', sa.Integer(), nullable=False),
        sa.Column('headlines', sa.JSON(), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint('symbol', 'day'),
    )


def downgrade() -> None:
    op.drop_table('news_scores')
