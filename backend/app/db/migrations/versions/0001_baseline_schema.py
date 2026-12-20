"""baseline schema

Revision ID: 0001
Revises:
Create Date: 2026-12-20 21:26:59.354972
"""

import sqlalchemy as sa
from alembic import op

revision = '0001'
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table('drawings',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('symbol', sa.String(length=32), nullable=False),
    sa.Column('timeframe', sa.String(length=8), nullable=True),
    sa.Column('kind', sa.String(length=8), nullable=False),
    sa.Column('points', sa.JSON(), nullable=False),
    sa.Column('color', sa.String(length=9), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
    sa.PrimaryKeyConstraint('id')
    )
    with op.batch_alter_table('drawings', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_drawings_symbol'), ['symbol'], unique=False)

    op.create_table('llm_usage',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('model', sa.String(length=64), nullable=False),
    sa.Column('input_tokens', sa.Integer(), nullable=False),
    sa.Column('output_tokens', sa.Integer(), nullable=False),
    sa.Column('cost_usd', sa.Float(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
    sa.PrimaryKeyConstraint('id')
    )
    op.create_table('positions',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('symbol', sa.String(length=32), nullable=False),
    sa.Column('quantity', sa.Float(), nullable=False),
    sa.Column('entry_price', sa.Float(), nullable=False),
    sa.Column('opened_at', sa.Date(), nullable=True),
    sa.Column('note', sa.String(length=200), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
    sa.PrimaryKeyConstraint('id')
    )
    with op.batch_alter_table('positions', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_positions_symbol'), ['symbol'], unique=False)

    op.create_table('signals',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('symbol', sa.String(length=32), nullable=False),
    sa.Column('asset_class', sa.String(length=8), nullable=False),
    sa.Column('timeframe', sa.String(length=8), nullable=False),
    sa.Column('bar_ts', sa.DateTime(timezone=True), nullable=False),
    sa.Column('status', sa.String(length=10), nullable=False),
    sa.Column('reasons', sa.JSON(), nullable=False),
    sa.Column('signal', sa.JSON(), nullable=True),
    sa.Column('risk', sa.JSON(), nullable=True),
    sa.Column('triage', sa.JSON(), nullable=True),
    sa.Column('audit', sa.JSON(), nullable=True),
    sa.Column('outcome', sa.String(length=12), nullable=True),
    sa.Column('outcome_r', sa.Float(), nullable=True),
    sa.Column('broker_order_id', sa.String(length=64), nullable=True),
    sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('symbol', 'timeframe', 'bar_ts')
    )
    with op.batch_alter_table('signals', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_signals_status'), ['status'], unique=False)
        batch_op.create_index(batch_op.f('ix_signals_symbol'), ['symbol'], unique=False)

    op.create_table('smart_alerts',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('key', sa.String(length=96), nullable=False),
    sa.Column('kind', sa.String(length=16), nullable=False),
    sa.Column('severity', sa.String(length=8), nullable=False),
    sa.Column('symbol', sa.String(length=32), nullable=True),
    sa.Column('title', sa.String(length=160), nullable=False),
    sa.Column('body', sa.String(length=600), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('key')
    )
    with op.batch_alter_table('smart_alerts', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_smart_alerts_created_at'), ['created_at'], unique=False)
        batch_op.create_index(batch_op.f('ix_smart_alerts_symbol'), ['symbol'], unique=False)

    op.create_table('strategy_alerts',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('strategy', sa.String(length=32), nullable=False),
    sa.Column('symbol', sa.String(length=32), nullable=False),
    sa.Column('asset_class', sa.String(length=8), nullable=False),
    sa.Column('bar_ts', sa.DateTime(timezone=True), nullable=False),
    sa.Column('action', sa.String(length=4), nullable=False),
    sa.Column('price', sa.Float(), nullable=False),
    sa.Column('guidance', sa.String(length=400), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('strategy', 'symbol', 'bar_ts')
    )
    with op.batch_alter_table('strategy_alerts', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_strategy_alerts_created_at'), ['created_at'], unique=False)
        batch_op.create_index(batch_op.f('ix_strategy_alerts_symbol'), ['symbol'], unique=False)

    op.create_table('target_weights',
    sa.Column('symbol', sa.String(length=32), nullable=False),
    sa.Column('weight_pct', sa.Float(), nullable=False),
    sa.PrimaryKeyConstraint('symbol')
    )
    op.create_table('verdict_state',
    sa.Column('symbol', sa.String(length=32), nullable=False),
    sa.Column('action', sa.String(length=16), nullable=False),
    sa.Column('bar_ts', sa.String(length=40), nullable=False),
    sa.PrimaryKeyConstraint('symbol')
    )
    op.create_table('watchlist_items',
    sa.Column('symbol', sa.String(length=32), nullable=False),
    sa.Column('asset_class', sa.String(length=8), nullable=False),
    sa.Column('name', sa.String(length=120), nullable=False),
    sa.Column('position', sa.Integer(), nullable=False),
    sa.Column('added_at', sa.DateTime(timezone=True), nullable=False),
    sa.PrimaryKeyConstraint('symbol')
    )
    with op.batch_alter_table('watchlist_items', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_watchlist_items_position'), ['position'], unique=False)



def downgrade() -> None:
    with op.batch_alter_table('watchlist_items', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_watchlist_items_position'))

    op.drop_table('watchlist_items')
    op.drop_table('verdict_state')
    op.drop_table('target_weights')
    with op.batch_alter_table('strategy_alerts', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_strategy_alerts_symbol'))
        batch_op.drop_index(batch_op.f('ix_strategy_alerts_created_at'))

    op.drop_table('strategy_alerts')
    with op.batch_alter_table('smart_alerts', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_smart_alerts_symbol'))
        batch_op.drop_index(batch_op.f('ix_smart_alerts_created_at'))

    op.drop_table('smart_alerts')
    with op.batch_alter_table('signals', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_signals_symbol'))
        batch_op.drop_index(batch_op.f('ix_signals_status'))

    op.drop_table('signals')
    with op.batch_alter_table('positions', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_positions_symbol'))

    op.drop_table('positions')
    op.drop_table('llm_usage')
    with op.batch_alter_table('drawings', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_drawings_symbol'))

    op.drop_table('drawings')
