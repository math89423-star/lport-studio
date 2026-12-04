"""add_provider_fields_to_llm_config

Revision ID: 4cf511f1636a
Revises: fix_bug_107_108
Create Date: 2026-04-28 10:47:19.284052

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '4cf511f1636a'
down_revision: Union[str, Sequence[str], None] = 'fix_bug_107_108'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table('llm_config') as batch_op:
        batch_op.add_column(sa.Column('provider', sa.String(50), nullable=False, server_default='custom'))
        batch_op.add_column(sa.Column('provider_name', sa.String(100), nullable=True, server_default=''))


def downgrade() -> None:
    with op.batch_alter_table('llm_config') as batch_op:
        batch_op.drop_column('provider_name')
        batch_op.drop_column('provider')
