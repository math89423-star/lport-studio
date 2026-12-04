"""merge VLM configs into unified llm_config table

Revision ID: a1b2c3d4e5f7
Revises: 77c7f8b581b9
Create Date: 2026-05-16

统一配置表：将 vlm_configs 合并进 llm_config，迁移已有数据后删除旧表。
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = 'a1b2c3d4e5f7'
down_revision: Union[str, Sequence[str], None] = 'a1b2c3d4e5f6'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # 1. 给 llm_config 添加新列
    with op.batch_alter_table('llm_config') as batch_op:
        batch_op.add_column(sa.Column('vlm_resize_max_dim', sa.Integer(), nullable=True))
        batch_op.add_column(sa.Column('created_at', sa.DateTime(), nullable=True))
        batch_op.add_column(sa.Column('updated_at', sa.DateTime(), nullable=True))

    # 2. 迁移 vlm_configs 数据到 llm_config（保留已有配置）
    conn = op.get_bind()
    vlm_rows = conn.execute(sa.text("SELECT * FROM vlm_configs")).fetchall()
    now = sa.func.now()
    for row in vlm_rows:
        existing = conn.execute(
            sa.text("SELECT id FROM llm_config WHERE name = :name AND provider = :provider"),
            {"name": row.name, "provider": row.provider},
        ).first()
        if existing:
            # 同名同 provider 已存在 → 更新 base_url / model_name / is_active
            conn.execute(sa.text(
                "UPDATE llm_config SET base_url = COALESCE(:base_url, base_url), "
                "model_name = COALESCE(:model_name, model_name), "
                "is_active = :is_active OR is_active, "
                "updated_at = :now "
                "WHERE id = :id"
            ), {
                "base_url": row.base_url,
                "model_name": row.model_name,
                "is_active": row.is_active,
                "now": now,
                "id": existing.id,
            })
        else:
            conn.execute(sa.text(
                "INSERT INTO llm_config (name, provider, provider_name, api_key, base_url, "
                "model_name, is_active, vlm_resize_max_dim, created_at, updated_at) "
                "VALUES (:name, :provider, :provider_name, :api_key, :base_url, "
                ":model_name, :is_active, NULL, :now, :now)"
            ), {
                "name": row.name,
                "provider": row.provider,
                "provider_name": row.provider_name or "",
                "api_key": row.api_key,
                "base_url": row.base_url or "",
                "model_name": row.model_name or "",
                "is_active": row.is_active,
                "now": now,
            })

    # 3. 删除 vlm_configs 表
    op.drop_table('vlm_configs')


def downgrade() -> None:
    # 重建 vlm_configs 表
    op.create_table(
        'vlm_configs',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('name', sa.String(50), nullable=False),
        sa.Column('provider', sa.String(50), nullable=False),
        sa.Column('provider_name', sa.String(100), nullable=True),
        sa.Column('api_key', sa.String(200), nullable=False),
        sa.Column('base_url', sa.String(200), nullable=True),
        sa.Column('model_name', sa.String(100), nullable=True),
        sa.Column('is_active', sa.Boolean(), default=False),
        sa.Column('created_at', sa.DateTime(), nullable=True),
        sa.Column('updated_at', sa.DateTime(), nullable=True),
    )

    # 从 llm_config 回迁 VLM 特征的数据（provider 为 VLM 类型的）
    conn = op.get_bind()
    vlm_providers = ('nano_banana', 'gemini', 'gpt4v', 'claude', 'vectorengine')
    for provider in vlm_providers:
        rows = conn.execute(
            sa.text("SELECT * FROM llm_config WHERE provider = :provider"),
            {"provider": provider},
        ).fetchall()
        for row in rows:
            conn.execute(sa.text(
                "INSERT INTO vlm_configs (name, provider, provider_name, api_key, "
                "base_url, model_name, is_active, created_at, updated_at) "
                "VALUES (:name, :provider, :provider_name, :api_key, :base_url, "
                ":model_name, :is_active, :created_at, :updated_at)"
            ), {
                "name": row.name,
                "provider": row.provider,
                "provider_name": row.provider_name or "",
                "api_key": row.api_key,
                "base_url": row.base_url,
                "model_name": row.model_name,
                "is_active": row.is_active,
                "created_at": row.created_at,
                "updated_at": row.updated_at,
            })

    # 删除 llm_config 中的新列
    with op.batch_alter_table('llm_config') as batch_op:
        batch_op.drop_column('vlm_resize_max_dim')
        batch_op.drop_column('created_at')
        batch_op.drop_column('updated_at')
