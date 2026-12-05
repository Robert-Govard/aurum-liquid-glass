"""add allocation profiles and rules

Revision ID: c7a1d5e93f20
Revises: b2f6c3d8e451
Create Date: 2026-12-05 18:30:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'c7a1d5e93f20'
down_revision: Union[str, None] = 'b2f6c3d8e451'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        'allocation_profiles',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('name', sa.String(length=100), nullable=False),
        sa.Column(
            'kind',
            sa.Enum('PLAN_FILL', 'PERCENT', name='allocation_kind', native_enum=False, length=10),
            nullable=False,
        ),
        sa.Column('remainder_account_id', sa.Integer(), nullable=True),
        sa.Column('sort_order', sa.Integer(), nullable=False),
        sa.Column('user_id', sa.Integer(), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.ForeignKeyConstraint(['remainder_account_id'], ['accounts.id'], ondelete='SET NULL'),
        sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index('ix_allocation_profiles_user_id', 'allocation_profiles', ['user_id'])
    op.create_table(
        'allocation_rules',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('profile_id', sa.Integer(), nullable=False),
        sa.Column('account_id', sa.Integer(), nullable=False),
        sa.Column('goal_id', sa.Integer(), nullable=True),
        sa.Column('amount', sa.Numeric(precision=14, scale=2), nullable=True),
        sa.Column('percent', sa.Numeric(precision=5, scale=2), nullable=True),
        sa.Column('sort_order', sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(['profile_id'], ['allocation_profiles.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['account_id'], ['accounts.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['goal_id'], ['goals.id'], ondelete='SET NULL'),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index('ix_allocation_rules_profile_id', 'allocation_rules', ['profile_id'])


def downgrade() -> None:
    op.drop_index('ix_allocation_rules_profile_id', table_name='allocation_rules')
    op.drop_table('allocation_rules')
    op.drop_index('ix_allocation_profiles_user_id', table_name='allocation_profiles')
    op.drop_table('allocation_profiles')
