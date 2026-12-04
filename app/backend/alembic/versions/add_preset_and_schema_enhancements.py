"""add_preset_and_schema_enhancements

Revision ID: add_preset_enhancements
Revises: fix_bug_107_108
Create Date: 2026-05-11 15:45:00.000000

为 WorkflowPreset 和 ParamSchema 添加缩略图和标签支持
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'add_preset_enhancements'
down_revision: Union[str, Sequence[str], None] = 'fix_bug_107_108'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    # 为 workflow_presets 添加新字段
    op.add_column('workflow_presets', sa.Column('thumbnail_url', sa.String(500), nullable=True))
    op.add_column('workflow_presets', sa.Column('tags', sa.Text, nullable=True))

    # 为 workflow_presets 添加 param_schema_id 外键（如果不存在）
    # 先检查列是否存在，避免重复添加
    conn = op.get_bind()
    inspector = sa.inspect(conn)
    columns = [col['name'] for col in inspector.get_columns('workflow_presets')]

    if 'param_schema_id' not in columns:
        op.add_column('workflow_presets', sa.Column('param_schema_id', sa.String(36), nullable=True))
        op.create_foreign_key(
            'fk_workflow_presets_param_schema_id',
            'workflow_presets', 'param_schemas',
            ['param_schema_id'], ['id'],
            ondelete='CASCADE'
        )
        op.create_index('ix_workflow_presets_param_schema_id', 'workflow_presets', ['param_schema_id'])

    # 为 param_schemas 添加缩略图字段
    op.add_column('param_schemas', sa.Column('thumbnail_url', sa.String(500), nullable=True))


def downgrade() -> None:
    """Downgrade schema."""
    # 移除 param_schemas 的缩略图字段
    op.drop_column('param_schemas', 'thumbnail_url')

    # 移除 workflow_presets 的新字段
    conn = op.get_bind()
    inspector = sa.inspect(conn)
    columns = [col['name'] for col in inspector.get_columns('workflow_presets')]

    if 'param_schema_id' in columns:
        op.drop_index('ix_workflow_presets_param_schema_id', 'workflow_presets')
        op.drop_constraint('fk_workflow_presets_param_schema_id', 'workflow_presets', type_='foreignkey')
        op.drop_column('workflow_presets', 'param_schema_id')

    op.drop_column('workflow_presets', 'tags')
    op.drop_column('workflow_presets', 'thumbnail_url')
