"""Allocation: split the leftover across several accounts by percent

Revision ID: b8e2d4f6a1c3
Revises: a3d5f7b9c1e2
Create Date: 2026-12-09 12:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'b8e2d4f6a1c3'
down_revision: Union[str, None] = 'a3d5f7b9c1e2'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        'allocation_remainder_shares',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column(
            'profile_id', sa.Integer(), sa.ForeignKey('allocation_profiles.id', ondelete='CASCADE'), nullable=False
        ),
        sa.Column('account_id', sa.Integer(), sa.ForeignKey('accounts.id', ondelete='CASCADE'), nullable=False),
        sa.Column('percent', sa.Numeric(precision=5, scale=2), nullable=False),
        sa.Column('sort_order', sa.Integer(), nullable=False, server_default='0'),
    )
    op.create_index(
        'ix_allocation_remainder_shares_profile_id', 'allocation_remainder_shares', ['profile_id']
    )
    # The old single remainder account becomes one share of 100%.
    op.execute(
        "INSERT INTO allocation_remainder_shares (profile_id, account_id, percent, sort_order) "
        "SELECT id, remainder_account_id, 100, 0 FROM allocation_profiles WHERE remainder_account_id IS NOT NULL"
    )
    op.drop_column('allocation_profiles', 'remainder_account_id')


def downgrade() -> None:
    op.add_column(
        'allocation_profiles',
        sa.Column(
            'remainder_account_id', sa.Integer(), sa.ForeignKey('accounts.id', ondelete='SET NULL'), nullable=True
        ),
    )
    # Back to one account: the largest share (first by order on a tie).
    op.execute(
        "UPDATE allocation_profiles p SET remainder_account_id = s.account_id FROM ("
        "  SELECT DISTINCT ON (profile_id) profile_id, account_id FROM allocation_remainder_shares"
        "  ORDER BY profile_id, percent DESC, sort_order"
        ") s WHERE s.profile_id = p.id"
    )
    op.drop_index('ix_allocation_remainder_shares_profile_id', table_name='allocation_remainder_shares')
    op.drop_table('allocation_remainder_shares')
