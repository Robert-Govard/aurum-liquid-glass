"""Savings plan: a mode that sets the business/cushion/life budget shares

Revision ID: a3d5f7b9c1e2
Revises: e1a7c3f5b902
Create Date: 2026-12-07 21:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'a3d5f7b9c1e2'
down_revision: Union[str, None] = 'e1a7c3f5b902'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        'savings_plans',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('user_id', sa.Integer(), sa.ForeignKey('users.id', ondelete='CASCADE'), nullable=False, unique=True),
        sa.Column('mode', sa.String(length=20), nullable=False, server_default='manual'),
        sa.Column('business_budget_id', sa.Integer(), sa.ForeignKey('budgets.id', ondelete='SET NULL'), nullable=True),
        sa.Column('cushion_budget_id', sa.Integer(), sa.ForeignKey('budgets.id', ondelete='SET NULL'), nullable=True),
        sa.Column('life_budget_id', sa.Integer(), sa.ForeignKey('budgets.id', ondelete='SET NULL'), nullable=True),
        sa.Column('goal_amount', sa.Numeric(precision=14, scale=2), nullable=True),
        sa.Column('goal_date', sa.Date(), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )


def downgrade() -> None:
    op.drop_table('savings_plans')
