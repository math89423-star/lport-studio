"""add_workflow_presets_table

Revision ID: 4545d9dc1b08
Revises: f7dc8a54f217
Create Date: 2026-04-23 12:00:36.997861

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '4545d9dc1b08'
down_revision: Union[str, Sequence[str], None] = 'f7dc8a54f217'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table(
        'workflow_presets',
        sa.Column('id', sa.String(36), primary_key=True),
        sa.Column('template_id', sa.String(36), nullable=False),
        sa.Column('name', sa.String(100), nullable=False),
        sa.Column('description', sa.Text, nullable=True),
        sa.Column('params_data', sa.Text, nullable=False),
        sa.Column('is_default', sa.Boolean, default=False, nullable=False),
        sa.Column('usage_count', sa.Integer, default=0, nullable=False),
        sa.Column('created_at', sa.DateTime, nullable=False),
        sa.Column('updated_at', sa.DateTime, nullable=False),
        sa.ForeignKeyConstraint(['template_id'], ['workflow_templates.id'], ondelete='CASCADE'),
    )
    op.create_index('ix_workflow_presets_template_id', 'workflow_presets', ['template_id'])
    op.create_index('ix_workflow_presets_is_default', 'workflow_presets', ['is_default'])


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_index('ix_workflow_presets_is_default', 'workflow_presets')
    op.drop_index('ix_workflow_presets_template_id', 'workflow_presets')
    op.drop_table('workflow_presets')
