"""add workflow_runs / node_runs / execution_events tables

Revision ID: a1b2c3d4e5f6
Revises: fix_bug_107_108
Create Date: 2026-05-16 12:00:00.000000

"""
from alembic import op
import sqlalchemy as sa


revision = 'a1b2c3d4e5f6'
down_revision = 'fix_bug_107_108'
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        'workflow_runs',
        sa.Column('id', sa.String(36), nullable=False),
        sa.Column('status', sa.String(20), nullable=False, server_default='queued'),
        sa.Column('nodes_json', sa.Text(), nullable=False),
        sa.Column('edges_json', sa.Text(), nullable=False),
        sa.Column('final_output', sa.Text(), nullable=True),
        sa.Column('started_at', sa.DateTime(), nullable=True),
        sa.Column('completed_at', sa.DateTime(), nullable=True),
        sa.Column('created_at', sa.DateTime(), nullable=True),
        sa.Column('updated_at', sa.DateTime(), nullable=True),
        sa.PrimaryKeyConstraint('id'),
    )

    op.create_table(
        'node_runs',
        sa.Column('id', sa.String(36), nullable=False),
        sa.Column('workflow_run_id', sa.String(36), nullable=False),
        sa.Column('node_id', sa.String(100), nullable=False),
        sa.Column('node_type', sa.String(100), nullable=False),
        sa.Column('status', sa.String(20), nullable=False, server_default='queued'),
        sa.Column('engine_type', sa.String(50), nullable=True),
        sa.Column('attempt', sa.Integer(), nullable=False, server_default='1'),
        sa.Column('input_snapshot', sa.Text(), nullable=True),
        sa.Column('output_snapshot', sa.Text(), nullable=True),
        sa.Column('error_code', sa.String(50), nullable=True),
        sa.Column('failure_reason', sa.Text(), nullable=True),
        sa.Column('retryable', sa.Boolean(), nullable=True),
        sa.Column('started_at', sa.DateTime(), nullable=True),
        sa.Column('completed_at', sa.DateTime(), nullable=True),
        sa.PrimaryKeyConstraint('id'),
        sa.ForeignKeyConstraint(['workflow_run_id'], ['workflow_runs.id']),
    )
    op.create_index('ix_node_runs_workflow_run_id', 'node_runs', ['workflow_run_id'])

    op.create_table(
        'execution_events',
        sa.Column('id', sa.String(36), nullable=False),
        sa.Column('workflow_run_id', sa.String(36), nullable=False),
        sa.Column('node_run_id', sa.String(36), nullable=True),
        sa.Column('event_type', sa.String(50), nullable=False),
        sa.Column('payload', sa.Text(), nullable=True),
        sa.Column('timestamp', sa.DateTime(), nullable=True),
        sa.PrimaryKeyConstraint('id'),
        sa.ForeignKeyConstraint(['workflow_run_id'], ['workflow_runs.id']),
        sa.ForeignKeyConstraint(['node_run_id'], ['node_runs.id']),
    )
    op.create_index('ix_execution_events_workflow_run_id', 'execution_events', ['workflow_run_id'])
    op.create_index('ix_execution_events_node_run_id', 'execution_events', ['node_run_id'])


def downgrade():
    op.drop_table('execution_events')
    op.drop_table('node_runs')
    op.drop_table('workflow_runs')
