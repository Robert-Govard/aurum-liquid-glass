"""«Оборот»: quantity and supplier link on a purchase

Revision ID: c6e9f2a4b738
Revises: b5d8e1f3a627
Create Date: 2026-12-06 16:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'c6e9f2a4b738'
down_revision: Union[str, None] = 'b5d8e1f3a627'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column('turnover_purchases', sa.Column('quantity', sa.Integer(), server_default='1', nullable=False))
    op.add_column('turnover_purchases', sa.Column('supplier_url', sa.String(length=500), nullable=True))


def downgrade() -> None:
    op.drop_column('turnover_purchases', 'supplier_url')
    op.drop_column('turnover_purchases', 'quantity')
