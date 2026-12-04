"""add_asset_tracking_to_task_log

Revision ID: d47e70aa8b27
Revises: 4545d9dc1b08
Create Date: 2026-04-23 12:02:40.749209

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'd47e70aa8b27'
down_revision: Union[str, Sequence[str], None] = '4545d9dc1b08'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column('task_logs', sa.Column('checkpoint_name', sa.String(255), nullable=True))
    op.add_column('task_logs', sa.Column('loras_used', sa.Text, nullable=True))
    op.add_column('task_logs', sa.Column('preset_id', sa.String(36), nullable=True))
    op.create_index('ix_task_logs_preset_id', 'task_logs', ['preset_id'])


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_index('ix_task_logs_preset_id', 'task_logs')
    op.drop_column('task_logs', 'preset_id')
    op.drop_column('task_logs', 'loras_used')
    op.drop_column('task_logs', 'checkpoint_name')
