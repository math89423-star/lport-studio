#!/usr/bin/env python3
# scripts/publish_existing_param_schemas.py
# 一次性：把历史参数单 is_published=False 批量置为 True，并同步到 plugin 仓储
#
# 背景：模版大盘创建/导入的参数单此前没设 is_published，也没同步到 plugin registry，
# 导致节点化管线页看不到。修复后新数据正常，历史数据用本脚本补。
#
# 用法：
#   python app/backend/scripts/publish_existing_param_schemas.py            # 预览
#   python app/backend/scripts/publish_existing_param_schemas.py --apply    # 真正写库

import sys
import os
import argparse

backend_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
sys.path.insert(0, backend_dir)

from src import create_app
from src.core.extensions import db
from src.models.param_schema import ParamSchema


def main():
    parser = argparse.ArgumentParser(description='批量发布历史参数单')
    parser.add_argument('--apply', action='store_true', help='实际写库；省略则仅预览')
    args = parser.parse_args()

    app = create_app()
    with app.app_context():
        print("\n" + "=" * 60)
        print("批量发布历史参数单" + ("（APPLY）" if args.apply else "（DRY-RUN）"))
        print("=" * 60)

        unpublished = ParamSchema.query.filter_by(is_published=False).all()
        print(f"\n待处理条数：{len(unpublished)}\n")

        for s in unpublished:
            tmpl = s.workflow_template_id or '-'
            print(f"  [{s.id}] {s.name}  engine={s.engine_type}  template={tmpl}")

        if not unpublished:
            print("无需处理。\n")
            return

        if not args.apply:
            print("\n以上条目将被置为 is_published=True。重跑并加 --apply 生效。\n")
            return

        for s in unpublished:
            s.is_published = True
        db.session.commit()
        print(f"\n✅ 已将 {len(unpublished)} 条参数单置为已发布。")

        from src.infrastructure.dynamic_plugin_loader import refresh_all_param_schemas
        count = refresh_all_param_schemas()
        print(f"✅ plugin 仓储已全量刷新：注入 {count} 条。\n")


if __name__ == '__main__':
    main()
