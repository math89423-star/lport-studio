#!/usr/bin/env python3
# scripts/init_builtin_param_schemas.py
# 初始化内置参数面单（云端图像生成）

import sys
import os

# 添加项目根目录到 Python 路径
backend_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
sys.path.insert(0, backend_dir)

from src import create_app
from src.services.param_schema_service import ParamSchemaService
from src.utils.logger import global_logger


def main():
    """初始化内置参数面单"""
    app = create_app()
    with app.app_context():
        print("\n" + "=" * 60)
        print("初始化内置参数面单")
        print("=" * 60 + "\n")

        try:
            ParamSchemaService.create_builtin_schemas()
            print("\n" + "=" * 60)
            print("✅ 初始化完成")
            print("=" * 60 + "\n")
        except Exception as e:
            print(f"\n❌ 初始化失败: {e}")
            import traceback
            traceback.print_exc()
            sys.exit(1)


if __name__ == '__main__':
    main()
