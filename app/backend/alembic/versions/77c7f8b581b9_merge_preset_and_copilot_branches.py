"""merge_preset_and_copilot_branches

Revision ID: 77c7f8b581b9
Revises: add_preset_enhancements, f6c8e82f566b
Create Date: 2026-05-11 16:11:01.808773

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '77c7f8b581b9'
down_revision: Union[str, Sequence[str], None] = ('add_preset_enhancements', 'f6c8e82f566b')
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    pass


def downgrade() -> None:
    """Downgrade schema."""
    pass
