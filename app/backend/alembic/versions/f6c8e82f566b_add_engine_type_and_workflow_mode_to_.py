"""add_engine_type_and_workflow_mode_to_copilot_sessions

Revision ID: f6c8e82f566b
Revises: 4cf511f1636a
Create Date: 2026-05-09 17:16:11.884995

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'f6c8e82f566b'
down_revision: Union[str, Sequence[str], None] = '4cf511f1636a'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    with op.batch_alter_table('copilot_sessions', schema=None) as batch_op:
        batch_op.add_column(sa.Column('engine_type', sa.String(length=20), nullable=True))
        batch_op.add_column(sa.Column('workflow_mode', sa.String(length=20), nullable=True))


def downgrade() -> None:
    """Downgrade schema."""
    with op.batch_alter_table('copilot_sessions', schema=None) as batch_op:
        batch_op.drop_column('workflow_mode')
        batch_op.drop_column('engine_type')
