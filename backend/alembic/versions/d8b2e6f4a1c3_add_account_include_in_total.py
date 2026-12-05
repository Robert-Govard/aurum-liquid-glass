"""add include_in_total to accounts

Revision ID: d8b2e6f4a1c3
Revises: c7a1d5e93f20
Create Date: 2026-12-05 20:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'd8b2e6f4a1c3'
down_revision: Union[str, None] = 'c7a1d5e93f20'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        'accounts',
        sa.Column('include_in_total', sa.Boolean(), server_default=sa.true(), nullable=False),
    )


def downgrade() -> None:
    op.drop_column('accounts', 'include_in_total')
