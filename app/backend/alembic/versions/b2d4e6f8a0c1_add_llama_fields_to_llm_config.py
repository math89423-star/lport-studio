"""add_llama_fields_to_llm_config

Revision ID: b2d4e6f8a0c1
Revises: 77c7f8b581b9
Create Date: 2026-05-18

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'b2d4e6f8a0c1'
down_revision: Union[str, Sequence[str], None] = '77c7f8b581b9'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table('llm_config') as batch_op:
        batch_op.add_column(sa.Column('llama_command', sa.Text, nullable=True))
        batch_op.add_column(sa.Column('llama_port', sa.Integer, nullable=True))
        batch_op.add_column(sa.Column('gpu_device', sa.Integer, nullable=True))


def downgrade() -> None:
    with op.batch_alter_table('llm_config') as batch_op:
        batch_op.drop_column('gpu_device')
        batch_op.drop_column('llama_port')
        batch_op.drop_column('llama_command')
