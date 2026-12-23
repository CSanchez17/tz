"""texts of SEC filings, downloaded once

Revision ID: 0011
Revises: 0010
Create Date: 2026-12-23 12:00:00
"""

import sqlalchemy as sa
from alembic import op

revision = '0011'
down_revision = '0010'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        'filing_texts',
        sa.Column('url', sa.String(length=300), nullable=False),
        sa.Column('item', sa.String(length=8), nullable=False),
        sa.Column('text', sa.Text(), nullable=False),
        sa.PrimaryKeyConstraint('url', 'item'),
    )


def downgrade() -> None:
    op.drop_table('filing_texts')
