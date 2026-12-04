"""add vlm_config table

Revision ID: f3a8d9e1c2b4
Revises: 9beaa9e5cfb1
Create Date: 2026-04-19 15:20:00.000000

"""
from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision = 'f3a8d9e1c2b4'
down_revision = 'bac6c4e9b8e9'
branch_labels = None
depends_on = None


def upgrade():
    # 创建 vlm_configs 表
    op.create_table(
        'vlm_configs',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('name', sa.String(length=50), nullable=False),
        sa.Column('provider', sa.String(length=50), nullable=False, server_default='nano_banana'),
        sa.Column('api_key', sa.String(length=200), nullable=False),
        sa.Column('base_url', sa.String(length=200), nullable=True),
        sa.Column('model_name', sa.String(length=100), nullable=True),
        sa.Column('is_active', sa.Boolean(), nullable=True, server_default='0'),
        sa.Column('created_at', sa.DateTime(), nullable=True),
        sa.Column('updated_at', sa.DateTime(), nullable=True),
        sa.PrimaryKeyConstraint('id')
    )


def downgrade():
    # 删除 vlm_configs 表
    op.drop_table('vlm_configs')
