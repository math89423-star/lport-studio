"""drop_llama_fields_from_llm_config

Revision ID: d1e2f3a4b5c6
Revises: 98ead03ba466
Create Date: 2026-05-19

移除 llm_config 表中的 llama_command / llama_port / gpu_device 三个死字段。
host_server 不再负责远程拉起 llama.cpp —— llama.cpp 与云端模型无异，只做连通性检测。
"""

import logging
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

logger = logging.getLogger("alembic.migration")

# revision identifiers, used by Alembic.
revision: str = 'd1e2f3a4b5c6'
down_revision: Union[str, Sequence[str], None] = '98ead03ba466'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # 1. 查询即将丢失的数据，写入日志
    conn = op.get_bind()
    rows = conn.execute(
        sa.text(
            "SELECT id, name, llama_command FROM llm_config "
            "WHERE llama_command IS NOT NULL AND llama_command != ''"
        )
    ).fetchall()

    if rows:
        logger.warning(
            "[MIGRATION] 即将丢弃 %s 条记录的 llama_command 数据", len(rows)
        )
        for row in rows:
            logger.warning(
                "[MIGRATION] 即将丢弃 llama_command: id=%s name=%s value=%s",
                row[0], row[1], row[2],
            )
    else:
        logger.info(
            "[MIGRATION] 没有非空的 llama_command 记录，安全 drop"
        )

    # 2. 删除三列
    with op.batch_alter_table('llm_config') as batch_op:
        batch_op.drop_column('llama_command')
        batch_op.drop_column('llama_port')
        batch_op.drop_column('gpu_device')


def downgrade() -> None:
    with op.batch_alter_table('llm_config') as batch_op:
        batch_op.add_column(sa.Column('gpu_device', sa.Integer, nullable=True))
        batch_op.add_column(sa.Column('llama_port', sa.Integer, nullable=True))
        batch_op.add_column(sa.Column('llama_command', sa.Text, nullable=True))
