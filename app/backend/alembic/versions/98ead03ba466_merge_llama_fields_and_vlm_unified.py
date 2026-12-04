"""merge_llama_fields_and_vlm_unified

Revision ID: 98ead03ba466
Revises: b2d4e6f8a0c1, a1b2c3d4e5f7
Create Date: 2026-05-18 16:03:20.107881

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '98ead03ba466'
down_revision: Union[str, Sequence[str], None] = ('b2d4e6f8a0c1', 'a1b2c3d4e5f7')
branch_labels: Union[str, Sequence[str], None] = ('main',)
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    pass


def downgrade() -> None:
    """Downgrade schema."""
    pass
