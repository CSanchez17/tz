"""headlines a user marked as good, bad or neutral by hand

Revision ID: 0009
Revises: 0008
Create Date: 2026-12-23 11:00:00
"""

import sqlalchemy as sa
from alembic import op

revision = '0009'
down_revision = '0008'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        'news_marks',
        sa.Column('user_id', sa.Integer(), nullable=False),
        sa.Column('symbol', sa.String(length=32), nullable=False),
        sa.Column('headline', sa.String(length=500), nullable=False),
        sa.Column('mark', sa.String(length=8), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('user_id', 'symbol', 'headline'),
    )


def downgrade() -> None:
    op.drop_table('news_marks')
