"""Monthly income, budgets as a % of it, allocation rules fed from a budget,
and a bank name on accounts

Revision ID: e1a7c3f5b902
Revises: c6e9f2a4b738
Create Date: 2026-12-07 12:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'e1a7c3f5b902'
down_revision: Union[str, None] = 'c6e9f2a4b738'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column('app_settings', sa.Column('monthly_income', sa.Numeric(precision=14, scale=2), nullable=True))
    op.add_column('budgets', sa.Column('percent', sa.Numeric(precision=5, scale=2), nullable=True))
    op.add_column(
        'allocation_rules',
        sa.Column('amount_from_budget', sa.Boolean(), server_default=sa.false(), nullable=False),
    )
    op.add_column('accounts', sa.Column('bank', sa.String(length=60), nullable=True))


def downgrade() -> None:
    op.drop_column('accounts', 'bank')
    op.drop_column('allocation_rules', 'amount_from_budget')
    op.drop_column('budgets', 'percent')
    op.drop_column('app_settings', 'monthly_income')
