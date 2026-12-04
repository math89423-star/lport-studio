# backend/scripts/verify_sdxl_workflows.py
"""
验证 SDXL 工作流导入结果

用法:
    python backend/scripts/verify_sdxl_workflows.py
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

def verify_workflows():
    """验证 SDXL 工作流导入结果"""
    app = create_app()
    with app.app_context():
        print("🔍 验证 SDXL 工作流导入结果...\n")

        # 查询两个 SDXL 工作流
        t2m = WorkflowTemplate.query.filter_by(name="SDXL 文生图核心流程").first()
        m2m = WorkflowTemplate.query.filter_by(name="SDXL 多控制网核心流程").first()

        if not t2m:
            print("❌ 未找到 SDXL 文生图核心流程")
            return

        if not m2m:
            print("❌ 未找到 SDXL 多控制网核心流程")
            return

        # 验证 T2M 工作流
        print("=" * 60)
        print(f"📋 工作流: {t2m.name}")
        print(f"   分类: {t2m.category}")
        print(f"   描述: {t2m.description}")
        print(f"   需要图片: {t2m.requires_image}")
        print(f"   最小显存: {t2m.min_vram_mb} MB")
        print(f"   预计时间: {t2m.estimated_time_sec} 秒")

        t2m_params = json.loads(t2m.exposed_params)
        print(f"\n   发现 {len(t2m_params)} 个可控参数:")

        # 按类型分组显示
        param_groups = {}
        for param in t2m_params:
            param_type = param.get('type', 'unknown')
            if param_type not in param_groups:
                param_groups[param_type] = []
            param_groups[param_type].append(param)

        for param_type, params in param_groups.items():
            print(f"\n   [{param_type}] 类型参数 ({len(params)} 个):")
            for p in params:
                node_id = p.get('node_id', 'N/A')
                field = p.get('field', 'N/A')
                label = p.get('label', 'N/A')
                semantic_role = p.get('semantic_role', 'N/A')
                print(f"      - {label} (node_{node_id}.{field}) [role: {semantic_role}]")

        # 验证 M2M 工作流
        print("\n" + "=" * 60)
        print(f"📋 工作流: {m2m.name}")
        print(f"   分类: {m2m.category}")
        print(f"   描述: {m2m.description}")
        print(f"   需要图片: {m2m.requires_image}")
        print(f"   最小显存: {m2m.min_vram_mb} MB")
        print(f"   预计时间: {m2m.estimated_time_sec} 秒")

        m2m_params = json.loads(m2m.exposed_params)
        print(f"\n   发现 {len(m2m_params)} 个可控参数:")

        # 按类型分组显示
        param_groups = {}
        for param in m2m_params:
            param_type = param.get('type', 'unknown')
            if param_type not in param_groups:
                param_groups[param_type] = []
            param_groups[param_type].append(param)

        for param_type, params in param_groups.items():
            print(f"\n   [{param_type}] 类型参数 ({len(params)} 个):")
            for p in params:
                node_id = p.get('node_id', 'N/A')
                field = p.get('field', 'N/A')
                label = p.get('label', 'N/A')
                semantic_role = p.get('semantic_role', 'N/A')
                print(f"      - {label} (node_{node_id}.{field}) [role: {semantic_role}]")

        print("\n" + "=" * 60)
        print("✅ 验证完成！")

if __name__ == '__main__':
    verify_workflows()
