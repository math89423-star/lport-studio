"""add checkpoint fields and breakpoints table

Revision ID: c1d2e3f4a5b6
Revises: a1b2c3d4e5f6
Create Date: 2026-06-05

扩展 execution 三表以支持执行控制面 Phase 1:
- workflow_runs: 新增 paused_at_node_id, pause_reason, revision
- node_runs: 新增 input_hash, output_hash
- breakpoints: 新表
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'c1d2e3f4a5b6'
down_revision: Union[str, None] = 'a1b2c3d4e5f6'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # ── workflow_runs 扩展 ──
    op.add_column('workflow_runs', sa.Column(
        'paused_at_node_id', sa.String(100), nullable=True
    ))
    op.add_column('workflow_runs', sa.Column(
        'pause_reason', sa.String(50), nullable=True
    ))
    op.add_column('workflow_runs', sa.Column(
        'revision', sa.Integer(), nullable=False, server_default='0'
    ))

    # ── node_runs 扩展 ──
    op.add_column('node_runs', sa.Column(
        'input_hash', sa.String(64), nullable=True
    ))
    op.create_index(
        'ix_node_runs_input_hash', 'node_runs', ['input_hash']
    )
    op.add_column('node_runs', sa.Column(
        'output_hash', sa.String(64), nullable=True
    ))

    # ── breakpoints 新表 ──
    op.create_table(
        'breakpoints',
        sa.Column('id', sa.String(36), primary_key=True),
        sa.Column('run_id', sa.String(36), sa.ForeignKey('workflow_runs.id'),
                  nullable=False, index=True),
        sa.Column('node_id', sa.String(100), nullable=False),
        sa.Column('scope', sa.String(20), nullable=False, server_default='run'),
        sa.Column('mode', sa.String(20), nullable=False, server_default='pause_after'),
        sa.Column('source', sa.String(20), nullable=False, server_default='user_manual'),
        sa.Column('gate_policy', sa.String(20), nullable=False, server_default='global_barrier'),
        sa.Column('active', sa.Boolean(), nullable=False, server_default='1'),
        sa.Column('created_at', sa.DateTime(), nullable=True),
        sa.Column('updated_at', sa.DateTime(), nullable=True),
    )


def downgrade() -> None:
    op.drop_table('breakpoints')

    op.drop_index('ix_node_runs_input_hash', table_name='node_runs')
    op.drop_column('node_runs', 'output_hash')
    op.drop_column('node_runs', 'input_hash')

    op.drop_column('workflow_runs', 'revision')
    op.drop_column('workflow_runs', 'pause_reason')
    op.drop_column('workflow_runs', 'paused_at_node_id')
