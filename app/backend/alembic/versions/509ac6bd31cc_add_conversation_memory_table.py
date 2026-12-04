"""add_conversation_memory_table

Revision ID: 509ac6bd31cc
Revises: f3a8d9e1c2b4
Create Date: 2026-04-19 22:53:09.514999

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '509ac6bd31cc'
down_revision: Union[str, Sequence[str], None] = 'f3a8d9e1c2b4'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table(
        'conversation_memory_records',
        sa.Column('id', sa.Integer(), autoincrement=True, nullable=False),
        sa.Column('session_id', sa.String(length=100), nullable=False),
        sa.Column('memory_json', sa.Text(), nullable=False),
        sa.Column('total_turns', sa.Integer(), nullable=False, server_default='0'),
        sa.Column('last_summarized_turn', sa.Integer(), nullable=False, server_default='0'),
        sa.Column('created_at', sa.DateTime(), nullable=False, server_default=sa.text('CURRENT_TIMESTAMP')),
        sa.Column('updated_at', sa.DateTime(), nullable=False, server_default=sa.text('CURRENT_TIMESTAMP')),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('session_id')
    )
    op.create_index(op.f('ix_conversation_memory_records_session_id'), 'conversation_memory_records', ['session_id'], unique=False)


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_index(op.f('ix_conversation_memory_records_session_id'), table_name='conversation_memory_records')
    op.drop_table('conversation_memory_records')
