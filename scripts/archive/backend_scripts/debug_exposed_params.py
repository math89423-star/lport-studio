# backend/scripts/debug_exposed_params.py
"""
调试 exposed_params 数据

用法:
    python backend/scripts/debug_exposed_params.py
"""
import os
import sys
import json
import io

# 设置 stdout 编码为 UTF-8
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')

# 将 backend 根目录加入系统路径
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

from app import create_app
from src.core.extensions import db
from src.models.workflow_template import WorkflowTemplate

def debug_exposed_params():
    """调试 exposed_params"""
    app = create_app()
    with app.app_context():
        print("🔍 调试 SDXL T2M exposed_params...\n")

        t2m = WorkflowTemplate.query.filter_by(name="SDXL 文生图核心流程").first()

        if not t2m:
            print("❌ 未找到工作流")
            return

        exposed_params = json.loads(t2m.exposed_params)

        print(f"📋 exposed_params 数量: {len(exposed_params)}\n")

        for i, param in enumerate(exposed_params):
            print(f"参数 #{i+1}:")
            print(f"  key: {param.get('key')}")
            print(f"  label: {param.get('label')}")
            print(f"  type: {param.get('type')}")
            print(f"  value_type: {param.get('value_type')}")
            print(f"  semantic_role: {param.get('semantic_role')}")
            print(f"  group: {param.get('group')}")
            print(f"  display_order: {param.get('display_order')}")
            print(f"  inject: {param.get('inject')}")
            print()

if __name__ == '__main__':
    debug_exposed_params()
