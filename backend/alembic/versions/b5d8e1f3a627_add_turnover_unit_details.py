"""«Оборот» unit details: clothing flag, size, photos

Revision ID: b5d8e1f3a627
Revises: a4f7c2e9d318
Create Date: 2026-12-06 14:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'b5d8e1f3a627'
down_revision: Union[str, None] = 'a4f7c2e9d318'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        'turnover_products', sa.Column('is_clothing', sa.Boolean(), server_default=sa.false(), nullable=False)
    )
    op.add_column('turnover_purchases', sa.Column('size', sa.String(length=20), nullable=True))
    op.create_table(
        'turnover_purchase_photos',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('user_id', sa.Integer(), sa.ForeignKey('users.id', ondelete='CASCADE'), nullable=False),
        sa.Column(
            'purchase_id', sa.Integer(), sa.ForeignKey('turnover_purchases.id', ondelete='CASCADE'), nullable=False
        ),
        sa.Column('content_type', sa.String(length=50), nullable=False),
        sa.Column('data', sa.LargeBinary(), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    )
    op.create_index('ix_turnover_purchase_photos_user_id', 'turnover_purchase_photos', ['user_id'])
    op.create_index('ix_turnover_purchase_photos_purchase_id', 'turnover_purchase_photos', ['purchase_id'])


def downgrade() -> None:
    op.drop_index('ix_turnover_purchase_photos_purchase_id', table_name='turnover_purchase_photos')
    op.drop_index('ix_turnover_purchase_photos_user_id', table_name='turnover_purchase_photos')
    op.drop_table('turnover_purchase_photos')
    op.drop_column('turnover_purchases', 'size')
    op.drop_column('turnover_products', 'is_clothing')
