"""auto mode of the practice account

Revision ID: 0016
Revises: 0015
Create Date: 2026-12-24 18:00:00
"""

import sqlalchemy as sa
from alembic import op

revision = '0016'
down_revision = '0015'
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table('users') as b:
        b.add_column(sa.Column('auto_trade', sa.Boolean(), server_default=sa.false(), nullable=False))
    with op.batch_alter_table('practice_trades') as b:
        b.add_column(sa.Column('reason', sa.String(length=160), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table('practice_trades') as b:
        b.drop_column('reason')
    with op.batch_alter_table('users') as b:
        b.drop_column('auto_trade')
