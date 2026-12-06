"""add account_id to budgets (envelope budgets)

Revision ID: a4f7c2e9d318
Revises: e3a9c7d5b214
Create Date: 2026-12-06 12:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'a4f7c2e9d318'
down_revision: Union[str, None] = 'e3a9c7d5b214'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Optional link to an envelope account: the Budget page fills the bar
    # from that account's balance. Deleting the account only drops the link.
    op.add_column('budgets', sa.Column('account_id', sa.Integer(), nullable=True))
    op.create_foreign_key(
        'budgets_account_id_fkey', 'budgets', 'accounts', ['account_id'], ['id'], ondelete='SET NULL'
    )


def downgrade() -> None:
    op.drop_constraint('budgets_account_id_fkey', 'budgets', type_='foreignkey')
    op.drop_column('budgets', 'account_id')
