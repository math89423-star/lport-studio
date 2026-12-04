"""add_semantic_role_and_value_type_to_exposed_params

Revision ID: 07142c18bda9
Revises: 3fee8ee7d38e
Create Date: 2026-04-17 12:01:30.667503

"""
from typing import Sequence, Union
import json

from alembic import op
import sqlalchemy as sa
from sqlalchemy import text


# revision identifiers, used by Alembic.
revision: str = '07142c18bda9'
down_revision: Union[str, Sequence[str], None] = '3fee8ee7d38e'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """
    为所有模板的 exposed_params 添加 semantic_role 和 value_type 字段

    注意: 这是数据迁移，不是 schema 迁移
    exposed_params 是 JSON 字段，我们需要更新其内容
    """
    conn = op.get_bind()

    # 获取所有模板
    result = conn.execute(text("SELECT id, exposed_params FROM workflow_templates"))

    for row in result:
        template_id = row[0]
        exposed_params_str = row[1]

        if not exposed_params_str:
            continue

        try:
            exposed_params = json.loads(exposed_params_str)

            # 确保是数组格式
            if not isinstance(exposed_params, list):
                continue

            # 为每个参数添加新字段
            modified = False
            for param in exposed_params:
                if not isinstance(param, dict):
                    continue

                # 添加 semantic_role (默认 null)
                if 'semantic_role' not in param:
                    param['semantic_role'] = None
                    modified = True

                # 添加 value_type (根据 type 推断)
                if 'value_type' not in param:
                    param_type = param.get('type')
                    if param_type == 'slider':
                        # slider 默认 float，除非 step 是整数且 min/max 也是整数
                        step = param.get('step', 0.1)
                        min_val = param.get('min', 0)
                        max_val = param.get('max', 100)
                        if isinstance(step, int) and isinstance(min_val, int) and isinstance(max_val, int):
                            param['value_type'] = 'int'
                        else:
                            param['value_type'] = 'float'
                    elif param_type == 'number':
                        # number 默认 float
                        param['value_type'] = 'float'
                    elif param_type == 'seed':
                        param['value_type'] = 'int'
                    elif param_type == 'boolean':
                        param['value_type'] = 'bool'
                    else:
                        # text, combo, asset_select, image_upload 等
                        param['value_type'] = 'string'
                    modified = True

            # 如果有修改，更新数据库
            if modified:
                updated_json = json.dumps(exposed_params, ensure_ascii=False)
                conn.execute(
                    text("UPDATE workflow_templates SET exposed_params = :params WHERE id = :id"),
                    {"params": updated_json, "id": template_id}
                )

        except json.JSONDecodeError:
            # 跳过无效的 JSON
            continue


def downgrade() -> None:
    """
    移除 semantic_role 和 value_type 字段
    """
    conn = op.get_bind()

    # 获取所有模板
    result = conn.execute(text("SELECT id, exposed_params FROM workflow_templates"))

    for row in result:
        template_id = row[0]
        exposed_params_str = row[1]

        if not exposed_params_str:
            continue

        try:
            exposed_params = json.loads(exposed_params_str)

            if not isinstance(exposed_params, list):
                continue

            # 移除新字段
            modified = False
            for param in exposed_params:
                if not isinstance(param, dict):
                    continue

                if 'semantic_role' in param:
                    del param['semantic_role']
                    modified = True

                if 'value_type' in param:
                    del param['value_type']
                    modified = True

            # 如果有修改，更新数据库
            if modified:
                updated_json = json.dumps(exposed_params, ensure_ascii=False)
                conn.execute(
                    text("UPDATE workflow_templates SET exposed_params = :params WHERE id = :id"),
                    {"params": updated_json, "id": template_id}
                )

        except json.JSONDecodeError:
            continue
