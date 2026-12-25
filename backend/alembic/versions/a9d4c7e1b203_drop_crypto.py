"""Remove the crypto section: drop its tables, turn crypto assets into OTHER

Revision ID: a9d4c7e1b203
Revises: f4b9d2e7a6c1
Create Date: 2026-12-25 12:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'a9d4c7e1b203'
down_revision: Union[str, None] = 'f4b9d2e7a6c1'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _timestamps() -> list[sa.Column]:
    return [
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    ]


def upgrade() -> None:
    # The assets themselves stay: their value is part of the net worth.
    op.execute("UPDATE assets SET asset_class = 'OTHER' WHERE asset_class = 'CRYPTO'")
    # Children before parents (holdings -> portfolios is ON DELETE RESTRICT).
    op.drop_table('crypto_sync_state')
    op.drop_table('crypto_transactions')
    op.drop_table('crypto_holdings')
    op.drop_table('crypto_portfolios')


def downgrade() -> None:
    # Restores the empty tables as they were at f4b9d2e7a6c1. The dropped
    # rows and the CRYPTO class of converted assets can't be brought back.
    op.create_table(
        'crypto_portfolios',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('name', sa.String(length=100), nullable=False),
        sa.Column('color', sa.String(length=7), nullable=True),
        sa.Column('is_archived', sa.Boolean(), nullable=False, server_default=sa.text('false')),
        *_timestamps(),
        sa.Column('user_id', sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(['user_id'], ['users.id'], name='fk_crypto_portfolios_user_id', ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index('ix_crypto_portfolios_user_id', 'crypto_portfolios', ['user_id'])
    op.create_table(
        'crypto_holdings',
        sa.Column('asset_id', sa.Integer(), nullable=False),
        sa.Column('coingecko_id', sa.String(length=100), nullable=False),
        sa.Column('symbol', sa.String(length=20), nullable=False),
        sa.Column('name', sa.String(length=150), nullable=False),
        sa.Column('thumb_url', sa.String(length=500), nullable=True),
        sa.Column('last_price', sa.Numeric(precision=38, scale=18), nullable=True),
        sa.Column('price_change_1h', sa.Numeric(precision=10, scale=4), nullable=True),
        sa.Column('price_change_24h', sa.Numeric(precision=10, scale=4), nullable=True),
        sa.Column('price_change_7d', sa.Numeric(precision=10, scale=4), nullable=True),
        *_timestamps(),
        sa.Column('portfolio_id', sa.Integer(), nullable=False),
        sa.Column('price_change_30d', sa.Numeric(precision=10, scale=4), nullable=True),
        sa.Column('price_change_1y', sa.Numeric(precision=10, scale=4), nullable=True),
        sa.Column('user_id', sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(['asset_id'], ['assets.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(
            ['portfolio_id'], ['crypto_portfolios.id'], name='fk_crypto_holdings_portfolio_id', ondelete='RESTRICT'
        ),
        sa.ForeignKeyConstraint(['user_id'], ['users.id'], name='fk_crypto_holdings_user_id', ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('asset_id'),
    )
    op.create_index('ix_crypto_holdings_user_id', 'crypto_holdings', ['user_id'])
    op.create_table(
        'crypto_transactions',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('asset_id', sa.Integer(), nullable=False),
        sa.Column(
            'type',
            sa.Enum('BUY', 'SELL', name='crypto_transaction_type', native_enum=False, length=10),
            nullable=False,
        ),
        sa.Column('quantity', sa.Numeric(precision=38, scale=18), nullable=False),
        sa.Column('price_per_unit', sa.Numeric(precision=38, scale=18), nullable=False),
        sa.Column('date', sa.Date(), nullable=False),
        sa.Column('note', sa.Text(), nullable=True),
        *_timestamps(),
        sa.Column('user_id', sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(['asset_id'], ['crypto_holdings.asset_id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['user_id'], ['users.id'], name='fk_crypto_transactions_user_id', ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index('ix_crypto_transactions_user_id', 'crypto_transactions', ['user_id'])
    op.create_table(
        'crypto_sync_state',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('last_synced_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('user_id', sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(['user_id'], ['users.id'], name='fk_crypto_sync_state_user_id', ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('user_id', name='uq_crypto_sync_state_user_id'),
    )
