"""re_add_llama_command_as_passive_storage

Revision ID: e3f4g5h6i7j8
Revises: d1e2f3a4b5c6
Create Date: 2026-05-19

重新添加 llama_command 列，但语义已变：
只作为用户"启动命令记事本"存储——用户编辑、保存、复制粘贴到 GPU 机器手动执行。
系统绝不在 host_server 端执行此命令。
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'e3f4g5h6i7j8'
down_revision: Union[str, Sequence[str], None] = 'd1e2f3a4b5c6'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table('llm_config') as batch_op:
        batch_op.add_column(sa.Column('llama_command', sa.Text, nullable=True))


def downgrade() -> None:
    with op.batch_alter_table('llm_config') as batch_op:
        batch_op.drop_column('llama_command')
