# scripts/migrate_param_schemas.py
# 数据迁移脚本：将 exposed_params 迁移到 ParamSchema

import sys
import os

# 添加项目根目录到 Python 路径
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

from app import create_app
from src.core.extensions import db
from src.models.workflow_template import WorkflowTemplate
from src.models.param_schema import ParamSchema
from src.services.param_schema_service import ParamSchemaService
import json


def migrate_exposed_params_to_schemas():
    """
    将 WorkflowTemplate.exposed_params 迁移到 ParamSchema

    策略（遵守三大铁律）：
    1. 为每个 template 创建对应的 ParamSchema
    2. 更新 template.param_schema_id
    3. 保留 template.exposed_params（向后兼容，铁律一：物理解耦）
    4. 不修改工作流拓扑（铁律三：语义隔离）
    """
    app = create_app()
    with app.app_context():
        print("=" * 60)
        print("开始迁移 exposed_params 到 ParamSchema")
        print("=" * 60)

        # 查询所有需要迁移的模板
        templates = WorkflowTemplate.query.filter(
            WorkflowTemplate.exposed_params.isnot(None),
            WorkflowTemplate.param_schema_id.is_(None)
        ).all()

        print(f"\n[INFO] 找到 {len(templates)} 个需要迁移的模板\n")

        success_count = 0
        skip_count = 0
        error_count = 0

        for template in templates:
            try:
                # 解析 exposed_params
                exposed_params = json.loads(template.exposed_params) if isinstance(template.exposed_params, str) else template.exposed_params

                if not exposed_params:
                    print(f"[SKIP]  跳过模板 {template.name} (ID: {template.id}) - exposed_params 为空")
                    skip_count += 1
                    continue

                # 创建 ParamSchema
                schema = ParamSchema(
                    name=f"{template.name} - 参数面单",
                    description=f"从模板 {template.name} 自动迁移",
                    version="1.0.0",
                    engine_type=template.target_engine or 'comfyui',
                    fields=json.dumps(exposed_params, ensure_ascii=False),
                    is_builtin=template.is_builtin or False,
                    is_published=True,
                    category=template.category
                )
                db.session.add(schema)
                db.session.flush()

                # 更新 template.param_schema_id
                template.param_schema_id = schema.id

                # 提交事务
                db.session.commit()

                print(f"[OK] 迁移成功: {template.name} (ID: {template.id}) → ParamSchema (ID: {schema.id})")
                success_count += 1

            except Exception as e:
                print(f"[ERROR] 迁移失败: {template.name} (ID: {template.id}) - {e}")
                db.session.rollback()
                error_count += 1
                continue

        print("\n" + "=" * 60)
        print("迁移完成")
        print("=" * 60)
        print(f"[OK] 成功: {success_count}")
        print(f"[SKIP]  跳过: {skip_count}")
        print(f"[ERROR] 失败: {error_count}")
        print(f"[INFO] 总计: {len(templates)}")
        print("=" * 60)


def create_builtin_schemas():
    """创建内置参数面单（云端图像等）"""
    app = create_app()
    with app.app_context():
        print("\n" + "=" * 60)
        print("创建内置参数面单")
        print("=" * 60)

        ParamSchemaService.create_builtin_schemas()

        print("=" * 60)


if __name__ == '__main__':
    print("\n[START] Param Schema Migration\n")

    # Step 1: 创建内置参数面单
    create_builtin_schemas()

    # Step 2: 迁移现有模板的 exposed_params
    migrate_exposed_params_to_schemas()

    print("\n[DONE] Migration Complete\n")
