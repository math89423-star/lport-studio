"""
Alembic migration: Add param_schemas table and decouple from workflow_templates

Revision ID: add_param_schemas
Revises: d47e70aa8b27
Create Date: 2026-04-26

"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import sqlite

# revision identifiers, used by Alembic.
revision = 'add_param_schemas'
down_revision = 'd47e70aa8b27'
branch_labels = None
depends_on = None


def upgrade():
    # 1. 创建 param_schemas 表
    op.create_table(
        'param_schemas',
        sa.Column('id', sa.String(36), primary_key=True),
        sa.Column('name', sa.String(100), nullable=False),
        sa.Column('description', sa.Text, nullable=True),
        sa.Column('version', sa.String(20), nullable=False, server_default='1.0.0'),
        sa.Column('engine_type', sa.String(50), nullable=False, server_default='comfyui'),
        sa.Column('fields', sa.Text, nullable=False),
        sa.Column('is_builtin', sa.Boolean, default=False),
        sa.Column('is_published', sa.Boolean, default=False),
        sa.Column('category', sa.String(50), nullable=True),
        sa.Column('usage_count', sa.Integer, default=0),
        sa.Column('created_at', sa.DateTime, server_default=sa.func.now()),
        sa.Column('updated_at', sa.DateTime, server_default=sa.func.now(), onupdate=sa.func.now())
    )

    # 创建索引
    op.create_index('idx_param_schemas_engine', 'param_schemas', ['engine_type'])
    op.create_index('idx_param_schemas_category', 'param_schemas', ['category'])
    op.create_index('idx_param_schemas_builtin', 'param_schemas', ['is_builtin'])
    op.create_index('idx_param_schemas_published', 'param_schemas', ['is_published'])

    # 2. 修改 workflow_templates 表
    # 添加 param_schema_id 外键
    op.add_column('workflow_templates', sa.Column('param_schema_id', sa.String(36), nullable=True))
    op.create_index('idx_workflow_templates_param_schema', 'workflow_templates', ['param_schema_id'])
    op.create_foreign_key(
        'fk_workflow_templates_param_schema',
        'workflow_templates', 'param_schemas',
        ['param_schema_id'], ['id'],
        ondelete='SET NULL'
    )

    # 修改 exposed_params 为可空（向后兼容）
    with op.batch_alter_table('workflow_templates') as batch_op:
        batch_op.alter_column('exposed_params', nullable=True)

    # 3. 修改 workflow_presets 表
    # 添加 param_schema_id 外键
    op.add_column('workflow_presets', sa.Column('param_schema_id', sa.String(36), nullable=True))
    op.create_index('idx_workflow_presets_param_schema', 'workflow_presets', ['param_schema_id'])
    op.create_foreign_key(
        'fk_workflow_presets_param_schema',
        'workflow_presets', 'param_schemas',
        ['param_schema_id'], ['id'],
        ondelete='CASCADE'
    )

    # 修改 template_id 为可空（支持双模式）
    with op.batch_alter_table('workflow_presets') as batch_op:
        batch_op.alter_column('template_id', nullable=True)


def downgrade():
    # 回滚 workflow_presets 修改
    with op.batch_alter_table('workflow_presets') as batch_op:
        batch_op.alter_column('template_id', nullable=False)

    op.drop_constraint('fk_workflow_presets_param_schema', 'workflow_presets', type_='foreignkey')
    op.drop_index('idx_workflow_presets_param_schema', 'workflow_presets')
    op.drop_column('workflow_presets', 'param_schema_id')

    # 回滚 workflow_templates 修改
    with op.batch_alter_table('workflow_templates') as batch_op:
        batch_op.alter_column('exposed_params', nullable=False)

    op.drop_constraint('fk_workflow_templates_param_schema', 'workflow_templates', type_='foreignkey')
    op.drop_index('idx_workflow_templates_param_schema', 'workflow_templates')
    op.drop_column('workflow_templates', 'param_schema_id')

    # 删除 param_schemas 表
    op.drop_index('idx_param_schemas_published', 'param_schemas')
    op.drop_index('idx_param_schemas_builtin', 'param_schemas')
    op.drop_index('idx_param_schemas_category', 'param_schemas')
    op.drop_index('idx_param_schemas_engine', 'param_schemas')
    op.drop_table('param_schemas')
