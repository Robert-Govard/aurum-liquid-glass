"""Quick entry: a personal key for recording an expense from an iPhone
shortcut, and the account it falls back to

Revision ID: f4b9d2e7a6c1
Revises: b8e2d4f6a1c3
Create Date: 2026-12-18 12:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'f4b9d2e7a6c1'
down_revision: Union[str, None] = 'b8e2d4f6a1c3'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column('app_settings', sa.Column('quick_token_hash', sa.String(length=64), nullable=True))
    op.create_unique_constraint('uq_app_settings_quick_token_hash', 'app_settings', ['quick_token_hash'])
    op.add_column(
        'app_settings',
        sa.Column(
            'quick_account_id', sa.Integer(), sa.ForeignKey('accounts.id', ondelete='SET NULL'), nullable=True
        ),
    )


def downgrade() -> None:
    op.drop_column('app_settings', 'quick_account_id')
    op.drop_constraint('uq_app_settings_quick_token_hash', 'app_settings', type_='unique')
    op.drop_column('app_settings', 'quick_token_hash')
