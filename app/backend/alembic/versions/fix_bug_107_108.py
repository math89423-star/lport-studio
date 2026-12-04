"""
BUG-107: Add exclusive_mode to gpu_configs
BUG-108: Add schema_version to workflow_templates

Revision ID: fix_bug_107_108
Revises: add_param_schemas
Create Date: 2026-04-28
"""
from alembic import op
import sqlalchemy as sa

revision = 'fix_bug_107_108'
down_revision = 'add_param_schemas'
branch_labels = None
depends_on = None


def upgrade():
    with op.batch_alter_table('gpu_configs') as batch_op:
        batch_op.add_column(
            sa.Column('exclusive_mode', sa.Boolean, nullable=False, server_default='0')
        )

    with op.batch_alter_table('workflow_templates') as batch_op:
        batch_op.add_column(
            sa.Column('schema_version', sa.String(16), nullable=False, server_default='v2.0')
        )


def downgrade():
    with op.batch_alter_table('workflow_templates') as batch_op:
        batch_op.drop_column('schema_version')

    with op.batch_alter_table('gpu_configs') as batch_op:
        batch_op.drop_column('exclusive_mode')
