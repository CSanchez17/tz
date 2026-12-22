"""share of the planned amount per strategy alert

Revision ID: 0005
Revises: 0004
Create Date: 2026-12-22 15:00:00
"""

import sqlalchemy as sa
from alembic import op

revision = '0005'
down_revision = '0004'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column('strategy_alerts', sa.Column('share', sa.Float(), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table('strategy_alerts', schema=None) as batch_op:
        batch_op.drop_column('share')
