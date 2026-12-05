"""add turnover (resale bookkeeping) tables and transactions.turnover_source

Revision ID: e3a9c7d5b214
Revises: d8b2e6f4a1c3
Create Date: 2026-12-05 21:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'e3a9c7d5b214'
down_revision: Union[str, None] = 'd8b2e6f4a1c3'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

_PURCHASE_STATUSES = (
    'ORDERED', 'PAID', 'IN_TRANSIT', 'RECEIVED', 'CHECKING', 'IN_STOCK', 'LISTED', 'SOLD', 'LOST', 'RETURNED'
)


def _timestamps() -> list[sa.Column]:
    return [
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    ]


def _money(name: str, nullable: bool = False, default: str | None = None) -> sa.Column:
    return sa.Column(
        name, sa.Numeric(14, 2), nullable=nullable, server_default=sa.text(default) if default is not None else None
    )


def upgrade() -> None:
    op.add_column('transactions', sa.Column('turnover_source', sa.String(length=20), nullable=True))

    op.create_table(
        'turnover_settings',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('user_id', sa.Integer(), nullable=False),
        sa.Column('business_account_id', sa.Integer(), nullable=True),
        sa.Column('start_date', sa.Date(), nullable=True),
        _money('capital_goal', default='100000'),
        sa.Column('profit_profile_id', sa.Integer(), nullable=True),
        sa.Column('purchase_category_id', sa.Integer(), nullable=True),
        sa.Column('sale_category_id', sa.Integer(), nullable=True),
        sa.Column('sale_costs_category_id', sa.Integer(), nullable=True),
        sa.Column('refund_category_id', sa.Integer(), nullable=True),
        _money('forecast_unit_cost', default='0'),
        _money('forecast_sale_price', default='0'),
        _money('forecast_sale_costs', default='0'),
        sa.Column('forecast_delay_months', sa.Integer(), server_default=sa.text('1'), nullable=False),
        _money('forecast_monthly_topup', default='0'),
        *_timestamps(),
        sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['business_account_id'], ['accounts.id'], ondelete='SET NULL'),
        sa.ForeignKeyConstraint(['profit_profile_id'], ['allocation_profiles.id'], ondelete='SET NULL'),
        sa.ForeignKeyConstraint(['purchase_category_id'], ['categories.id'], ondelete='SET NULL'),
        sa.ForeignKeyConstraint(['sale_category_id'], ['categories.id'], ondelete='SET NULL'),
        sa.ForeignKeyConstraint(['sale_costs_category_id'], ['categories.id'], ondelete='SET NULL'),
        sa.ForeignKeyConstraint(['refund_category_id'], ['categories.id'], ondelete='SET NULL'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('user_id'),
    )

    op.create_table(
        'turnover_products',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('user_id', sa.Integer(), nullable=False),
        sa.Column('name', sa.String(length=150), nullable=False),
        sa.Column('code_prefix', sa.String(length=20), nullable=False),
        _money('planned_cost', nullable=True),
        _money('planned_price', nullable=True),
        *_timestamps(),
        sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('user_id', 'code_prefix', name='uq_turnover_products_user_prefix'),
    )
    op.create_index('ix_turnover_products_user_id', 'turnover_products', ['user_id'])

    op.create_table(
        'turnover_purchases',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('user_id', sa.Integer(), nullable=False),
        sa.Column('product_id', sa.Integer(), nullable=False),
        sa.Column('unit_code', sa.String(length=40), nullable=False),
        sa.Column('seller', sa.String(length=150), nullable=True),
        sa.Column('ordered_date', sa.Date(), nullable=True),
        sa.Column('paid_date', sa.Date(), nullable=True),
        sa.Column('received_date', sa.Date(), nullable=True),
        sa.Column('listed_date', sa.Date(), nullable=True),
        sa.Column('write_off_date', sa.Date(), nullable=True),
        _money('cost'),
        _money('delivery_cost', default='0'),
        _money('extra_cost', default='0'),
        sa.Column('status', sa.Enum(*_PURCHASE_STATUSES, name='purchase_status', native_enum=False, length=20), nullable=False),
        sa.Column('paid_earlier', sa.Boolean(), server_default=sa.false(), nullable=False),
        _money('refund_amount', nullable=True),
        sa.Column('refund_date', sa.Date(), nullable=True),
        sa.Column('notes', sa.Text(), nullable=True),
        sa.Column('payment_transaction_id', sa.Integer(), nullable=True),
        sa.Column('refund_transaction_id', sa.Integer(), nullable=True),
        *_timestamps(),
        sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['product_id'], ['turnover_products.id'], ondelete='RESTRICT'),
        sa.ForeignKeyConstraint(['payment_transaction_id'], ['transactions.id'], ondelete='SET NULL'),
        sa.ForeignKeyConstraint(['refund_transaction_id'], ['transactions.id'], ondelete='SET NULL'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('user_id', 'unit_code', name='uq_turnover_purchases_user_code'),
    )
    op.create_index('ix_turnover_purchases_user_id', 'turnover_purchases', ['user_id'])

    op.create_table(
        'turnover_sales',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('user_id', sa.Integer(), nullable=False),
        sa.Column('purchase_id', sa.Integer(), nullable=False),
        sa.Column('sale_date', sa.Date(), nullable=False),
        _money('price'),
        _money('commission', default='0'),
        _money('buyer_delivery', default='0'),
        _money('other_costs', default='0'),
        sa.Column('status', sa.Enum('COMPLETED', 'RETURNED', name='sale_status', native_enum=False, length=20), nullable=False),
        sa.Column('notes', sa.Text(), nullable=True),
        sa.Column('income_transaction_id', sa.Integer(), nullable=True),
        sa.Column('costs_transaction_id', sa.Integer(), nullable=True),
        *_timestamps(),
        sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['purchase_id'], ['turnover_purchases.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['income_transaction_id'], ['transactions.id'], ondelete='SET NULL'),
        sa.ForeignKeyConstraint(['costs_transaction_id'], ['transactions.id'], ondelete='SET NULL'),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index('ix_turnover_sales_user_id', 'turnover_sales', ['user_id'])


def downgrade() -> None:
    op.drop_index('ix_turnover_sales_user_id', table_name='turnover_sales')
    op.drop_table('turnover_sales')
    op.drop_index('ix_turnover_purchases_user_id', table_name='turnover_purchases')
    op.drop_table('turnover_purchases')
    op.drop_index('ix_turnover_products_user_id', table_name='turnover_products')
    op.drop_table('turnover_products')
    op.drop_table('turnover_settings')
    op.drop_column('transactions', 'turnover_source')
