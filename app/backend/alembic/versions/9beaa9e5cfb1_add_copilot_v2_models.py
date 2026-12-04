"""add_copilot_v2_models

Revision ID: 9beaa9e5cfb1
Revises: 07142c18bda9
Create Date: 2026-04-17 14:03:41.102729

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '9beaa9e5cfb1'
down_revision: Union[str, Sequence[str], None] = '07142c18bda9'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    # 1. 创建 structured_intent_records 表
    op.create_table(
        'structured_intent_records',
        sa.Column('id', sa.Integer(), autoincrement=True, nullable=False),
        sa.Column('intent_id', sa.String(length=36), nullable=False),
        sa.Column('title', sa.String(length=200), nullable=True),
        sa.Column('payload_json', sa.Text(), nullable=False),
        sa.Column('schema_version', sa.String(length=16), nullable=False),
        sa.Column('parent_intent_id', sa.String(length=36), nullable=True),
        sa.Column('session_id', sa.Integer(), nullable=True),
        sa.Column('status', sa.String(length=20), nullable=False),
        sa.Column('created_at', sa.DateTime(), nullable=False),
        sa.Column('updated_at', sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(['session_id'], ['chat_sessions.id'], ),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('intent_id')
    )
    op.create_index(op.f('ix_structured_intent_records_intent_id'), 'structured_intent_records', ['intent_id'], unique=False)
    op.create_index(op.f('ix_structured_intent_records_parent_intent_id'), 'structured_intent_records', ['parent_intent_id'], unique=False)
    op.create_index(op.f('ix_structured_intent_records_status'), 'structured_intent_records', ['status'], unique=False)

    # 2. 创建 asset_metadata_records 表
    op.create_table(
        'asset_metadata_records',
        sa.Column('id', sa.Integer(), autoincrement=True, nullable=False),
        sa.Column('asset_type', sa.String(length=50), nullable=False),
        sa.Column('filename', sa.String(length=255), nullable=False),
        sa.Column('file_path', sa.String(length=500), nullable=True),
        sa.Column('metadata_json', sa.Text(), nullable=False),
        sa.Column('schema_version', sa.String(length=16), nullable=False),
        sa.Column('architecture_family', sa.String(length=50), nullable=True),
        sa.Column('semantic_role', sa.String(length=50), nullable=True),
        sa.Column('user_rating', sa.Integer(), nullable=True),
        sa.Column('is_enabled', sa.Boolean(), nullable=False),
        sa.Column('created_at', sa.DateTime(), nullable=False),
        sa.Column('updated_at', sa.DateTime(), nullable=False),
        sa.Column('last_used_at', sa.DateTime(), nullable=True),
        sa.Column('usage_count', sa.Integer(), nullable=False),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('filename')
    )
    op.create_index(op.f('ix_asset_metadata_records_architecture_family'), 'asset_metadata_records', ['architecture_family'], unique=False)
    op.create_index(op.f('ix_asset_metadata_records_asset_type'), 'asset_metadata_records', ['asset_type'], unique=False)
    op.create_index(op.f('ix_asset_metadata_records_filename'), 'asset_metadata_records', ['filename'], unique=False)
    op.create_index(op.f('ix_asset_metadata_records_is_enabled'), 'asset_metadata_records', ['is_enabled'], unique=False)
    op.create_index(op.f('ix_asset_metadata_records_semantic_role'), 'asset_metadata_records', ['semantic_role'], unique=False)

    # 3. 使用 batch 模式为 task_logs 添加 source_intent_id 字段
    with op.batch_alter_table('task_logs', schema=None) as batch_op:
        batch_op.add_column(sa.Column('source_intent_id', sa.String(length=36), nullable=True))
        batch_op.create_index(batch_op.f('ix_task_logs_source_intent_id'), ['source_intent_id'], unique=False)
        batch_op.create_foreign_key('fk_task_logs_source_intent_id', 'structured_intent_records', ['source_intent_id'], ['intent_id'])


def downgrade() -> None:
    """Downgrade schema."""
    # 1. 删除 task_logs 的 source_intent_id 字段
    with op.batch_alter_table('task_logs', schema=None) as batch_op:
        batch_op.drop_constraint('fk_task_logs_source_intent_id', type_='foreignkey')
        batch_op.drop_index(batch_op.f('ix_task_logs_source_intent_id'))
        batch_op.drop_column('source_intent_id')

    # 2. 删除 asset_metadata_records 表
    op.drop_index(op.f('ix_asset_metadata_records_semantic_role'), table_name='asset_metadata_records')
    op.drop_index(op.f('ix_asset_metadata_records_is_enabled'), table_name='asset_metadata_records')
    op.drop_index(op.f('ix_asset_metadata_records_filename'), table_name='asset_metadata_records')
    op.drop_index(op.f('ix_asset_metadata_records_asset_type'), table_name='asset_metadata_records')
    op.drop_index(op.f('ix_asset_metadata_records_architecture_family'), table_name='asset_metadata_records')
    op.drop_table('asset_metadata_records')

    # 3. 删除 structured_intent_records 表
    op.drop_index(op.f('ix_structured_intent_records_status'), table_name='structured_intent_records')
    op.drop_index(op.f('ix_structured_intent_records_parent_intent_id'), table_name='structured_intent_records')
    op.drop_index(op.f('ix_structured_intent_records_intent_id'), table_name='structured_intent_records')
    op.drop_table('structured_intent_records')
