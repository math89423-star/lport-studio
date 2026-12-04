# debug_workflow_conversion.py
"""
调试工作流转换问题
"""
import os
import sys
import json
import io

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), 'backend')))

from app import create_app
from src.models.workflow_template import WorkflowTemplate

def debug_conversion():
    app = create_app()
    with app.app_context():
        print("🔍 调试工作流转换...\n")

        t2m = WorkflowTemplate.query.filter_by(name="SDXL 文生图核心流程").first()

        if not t2m:
            print("❌ 未找到工作流")
            return

        workflow = json.loads(t2m.base_workflow)

        # 检查关键节点
        print("📋 检查关键节点的 inputs:\n")

        # KSampler
        if '1' in workflow:
            print("KSampler (节点 1):")
            print(f"  inputs: {json.dumps(workflow['1'].get('inputs', {}), indent=4, ensure_ascii=False)}")
            print()

        # CR LoRA Stack
        if '19' in workflow:
            print("CR LoRA Stack (节点 19):")
            print(f"  inputs: {json.dumps(workflow['19'].get('inputs', {}), indent=4, ensure_ascii=False)}")
            print()

        # SaveImage
        if '3' in workflow:
            print("SaveImage (节点 3):")
            print(f"  inputs: {json.dumps(workflow['3'].get('inputs', {}), indent=4, ensure_ascii=False)}")
            print()

if __name__ == '__main__':
    debug_conversion()
