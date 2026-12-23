"""headlines of the watched assets, kept for the news dots on the chart

Revision ID: 0010
Revises: 0009
Create Date: 2026-12-23 12:00:00
"""

import sqlalchemy as sa
from alembic import op

revision = '0010'
down_revision = '0009'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        'news_archive',
        sa.Column('symbol', sa.String(length=32), nullable=False),
        sa.Column('headline', sa.String(length=500), nullable=False),
        sa.Column('source', sa.String(length=100), nullable=True),
        sa.Column('url', sa.Text(), nullable=True),
        sa.Column('published_at', sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint('symbol', 'headline'),
    )


def downgrade() -> None:
    op.drop_table('news_archive')
