"""add_copilot_v2_tables

Revision ID: bac6c4e9b8e9
Revises: 9beaa9e5cfb1
Create Date: 2026-04-17 18:03:29.072499

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'bac6c4e9b8e9'
down_revision: Union[str, Sequence[str], None] = '9beaa9e5cfb1'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema (idempotent — skips if tables already exist from 9beaa9e5cfb1)."""
    bind = op.get_bind()
    inspector = sa.inspect(bind)

    # Create structured_intent_records table (skip if already exists)
    if 'structured_intent_records' not in inspector.get_table_names():
        op.create_table(
            'structured_intent_records',
            sa.Column('id', sa.Integer(), nullable=False),
            sa.Column('intent_id', sa.String(length=36), nullable=False),
            sa.Column('title', sa.String(length=200), nullable=True),
            sa.Column('payload_json', sa.Text(), nullable=False),
            sa.Column('schema_version', sa.String(length=16), nullable=False),
            sa.Column('parent_intent_id', sa.String(length=36), nullable=True),
            sa.Column('session_id', sa.Integer(), nullable=True),
            sa.Column('status', sa.String(length=20), nullable=False),
            sa.Column('created_at', sa.DateTime(), nullable=False),
            sa.Column('updated_at', sa.DateTime(), nullable=False),
            sa.PrimaryKeyConstraint('id'),
            sa.ForeignKeyConstraint(['session_id'], ['chat_sessions.id'], ),
        )
        op.create_index(op.f('ix_structured_intent_records_intent_id'), 'structured_intent_records', ['intent_id'], unique=True)
        op.create_index(op.f('ix_structured_intent_records_parent_intent_id'), 'structured_intent_records', ['parent_intent_id'], unique=False)
        op.create_index(op.f('ix_structured_intent_records_status'), 'structured_intent_records', ['status'], unique=False)

    # Create asset_metadata_records table (skip if already exists)
    if 'asset_metadata_records' not in inspector.get_table_names():
        op.create_table(
            'asset_metadata_records',
            sa.Column('id', sa.Integer(), nullable=False),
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
        )
        op.create_index(op.f('ix_asset_metadata_records_asset_type'), 'asset_metadata_records', ['asset_type'], unique=False)
        op.create_index(op.f('ix_asset_metadata_records_filename'), 'asset_metadata_records', ['filename'], unique=True)
        op.create_index(op.f('ix_asset_metadata_records_architecture_family'), 'asset_metadata_records', ['architecture_family'], unique=False)
        op.create_index(op.f('ix_asset_metadata_records_semantic_role'), 'asset_metadata_records', ['semantic_role'], unique=False)
        op.create_index(op.f('ix_asset_metadata_records_is_enabled'), 'asset_metadata_records', ['is_enabled'], unique=False)

    # Add source_intent_id to task_logs table (skip if column already exists)
    task_cols = [c['name'] for c in inspector.get_columns('task_logs')]
    if 'source_intent_id' not in task_cols:
        op.add_column('task_logs', sa.Column('source_intent_id', sa.String(length=36), nullable=True))
        op.create_index(op.f('ix_task_logs_source_intent_id'), 'task_logs', ['source_intent_id'], unique=False)
        op.create_foreign_key('fk_task_logs_source_intent_id', 'task_logs', 'structured_intent_records', ['source_intent_id'], ['intent_id'])


def downgrade() -> None:
    """Downgrade schema."""
    # Remove source_intent_id from task_logs
    op.drop_constraint('fk_task_logs_source_intent_id', 'task_logs', type_='foreignkey')
    op.drop_index(op.f('ix_task_logs_source_intent_id'), table_name='task_logs')
    op.drop_column('task_logs', 'source_intent_id')

    # Drop asset_metadata_records table
    op.drop_index(op.f('ix_asset_metadata_records_is_enabled'), table_name='asset_metadata_records')
    op.drop_index(op.f('ix_asset_metadata_records_semantic_role'), table_name='asset_metadata_records')
    op.drop_index(op.f('ix_asset_metadata_records_architecture_family'), table_name='asset_metadata_records')
    op.drop_index(op.f('ix_asset_metadata_records_filename'), table_name='asset_metadata_records')
    op.drop_index(op.f('ix_asset_metadata_records_asset_type'), table_name='asset_metadata_records')
    op.drop_table('asset_metadata_records')

    # Drop structured_intent_records table
    op.drop_index(op.f('ix_structured_intent_records_status'), table_name='structured_intent_records')
    op.drop_index(op.f('ix_structured_intent_records_parent_intent_id'), table_name='structured_intent_records')
    op.drop_index(op.f('ix_structured_intent_records_intent_id'), table_name='structured_intent_records')
    op.drop_table('structured_intent_records')
