"""daily record of the model portfolios on trial

Revision ID: 0008
Revises: 0007
Create Date: 2026-12-22 23:00:00
"""

import sqlalchemy as sa
from alembic import op

revision = '0008'
down_revision = '0007'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        'model_portfolio_days',
        sa.Column('portfolio', sa.String(length=20), nullable=False),
        sa.Column('day', sa.Date(), nullable=False),
        sa.Column('value', sa.Float(), nullable=False),
        sa.Column('weights', sa.JSON(), nullable=False),
        sa.PrimaryKeyConstraint('portfolio', 'day'),
    )


def downgrade() -> None:
    op.drop_table('model_portfolio_days')
