# backend/scripts/import_sdxl_workflows.py
"""
导入 SDXL 系列工作流到数据库

用法:
    python backend/scripts/import_sdxl_workflows.py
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
from src.services.workflow.template_scanner import TemplateScanner
from src.services.workflow.workflow_converter import WorkflowConverter

SDXL_TEMPLATES = [
    {
        "filename": "SDXL_T2M_CORE.json",
        "name": "SDXL 文生图核心流程",
        "description": "专为 SDXL 模型优化的文生图工作流，支持 6 个 LoRA 槽位、双提示词编码（text_g/text_l）、完整采样器参数配置",
        "category": "text2img",
        "model_family": "sdxl",
        "icon": "🎨",
        "requires_image": False,
        "min_vram_mb": 8000,
        "estimated_time_sec": 30
    },
    {
        "filename": "SDXL_M2M_CORE.json",
        "name": "SDXL 多控制网核心流程",
        "description": "专为 SDXL 模型优化的图生图工作流，支持 6 个 LoRA 槽位、6 个 ControlNet 槽位、底图输入、多参考图输入",
        "category": "img2img",
        "model_family": "sdxl",
        "icon": "🖼️",
        "requires_image": True,
        "min_vram_mb": 10000,
        "estimated_time_sec": 45
    }
]

def _fetch_object_info(comfyui_url: str = "http://localhost:8188") -> dict:
    """获取 ComfyUI object_info，失败则终止导入"""
    import requests
    try:
        resp = requests.get(f"{comfyui_url}/object_info", timeout=10)
        if resp.status_code == 200:
            return resp.json()
    except Exception:
        pass
    return None


def import_workflows():
    """导入 SDXL 工作流（要求 ComfyUI 正在运行）"""
    # 前置检查：ComfyUI 必须在线
    object_info = _fetch_object_info()
    if object_info is None:
        print("❌ ComfyUI 未运行或无法连接 (http://localhost:8188)")
        print("   请先启动 ComfyUI，再运行此脚本。")
        print("   原因：没有 object_info 会导致参数扫描严重缺失（只能识别 ~15% 的参数）。")
        sys.exit(1)

    print(f"✅ ComfyUI 已连接，object_info 包含 {len(object_info)} 个节点类型")

    app = create_app()
    with app.app_context():
        print("🚀 开始导入 SDXL 工作流...")

        base_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
        template_dir = os.path.join(base_dir, 'workflows_template')

        for spec in SDXL_TEMPLATES:
            existing = WorkflowTemplate.query.filter_by(name=spec["name"]).first()
            if existing:
                print(f"🗑️ 模板 [{spec['name']}] 已存在，执行硬删除后重新导入...")
                db.session.delete(existing)
                db.session.flush()

            file_path = os.path.join(template_dir, spec["filename"])
            if not os.path.exists(file_path):
                print(f"❌ 找不到文件: {file_path}")
                continue

            try:
                with open(file_path, 'r', encoding='utf-8') as f:
                    ui_workflow = json.load(f)

                print(f"📖 读取文件: {spec['filename']}")

                # 检测并转换格式
                format_type = WorkflowConverter.detect_format(ui_workflow)
                print(f"   └─ 检测到格式: {format_type}")

                if format_type == "frontend":
                    print(f"   └─ 转换 UI JSON → API JSON...")
                    convert_result = WorkflowConverter.convert_via_comfyui(ui_workflow, "http://localhost:8188")
                    if not convert_result["success"]:
                        print(f"❌ 转换失败: {convert_result['error']}")
                        continue
                    api_workflow = convert_result["api_workflow"]
                    print(f"   └─ 转换成功，共 {len(api_workflow)} 个节点")
                elif format_type == "api":
                    api_workflow = ui_workflow
                    print(f"   └─ 已是 API 格式，跳过转换")
                else:
                    print(f"❌ 未知格式，跳过")
                    continue

                # Scanner 扫描（使用 object_info 完整扫描）
                print(f"   └─ 扫描工作流参数...")
                scan_result = TemplateScanner.scan(api_workflow, object_info=object_info)

                exposed_params = scan_result["suggested_params"]
                topological_order = scan_result.get("topological_order", TemplateScanner.topological_sort(api_workflow))
                print(f"   └─ 发现 {len(exposed_params)} 个可控参数")
                print(f"   └─ 拓扑排序: {topological_order}")

                if scan_result.get("missing_nodes"):
                    for mn in scan_result["missing_nodes"]:
                        name = mn if isinstance(mn, str) else mn.get("class_type", mn)
                        print(f"   ⚠️  缺失节点: {name}")
                if scan_result.get("missing_models"):
                    for mm in scan_result["missing_models"]:
                        name = mm if isinstance(mm, str) else f"{mm.get('type', '')} {mm.get('name', '')}"
                        print(f"   ⚠️  缺失模型: {name}")

                # 包装 base_workflow 为标准格式
                wrapped_workflow = {
                    "api_format": api_workflow,
                    "frontend_format": ui_workflow if format_type == "frontend" else None,
                    "topological_order": topological_order
                }

                template = WorkflowTemplate(
                    name=spec["name"],
                    description=spec["description"],
                    category=spec["category"],
                    model_family=spec.get("model_family"),
                    icon=spec["icon"],
                    base_workflow=json.dumps(wrapped_workflow, ensure_ascii=False),
                    exposed_params=json.dumps(exposed_params, ensure_ascii=False),
                    requires_image=spec["requires_image"],
                    min_vram_mb=spec["min_vram_mb"],
                    estimated_time_sec=spec["estimated_time_sec"],
                    is_published=True,
                    is_builtin=True,
                    sort_order=100 + SDXL_TEMPLATES.index(spec)
                )
                db.session.add(template)
                print(f"✅ 成功导入: [{spec['name']}]")

            except Exception as e:
                print(f"❌ 导入 [{spec['name']}] 时发生错误: {str(e)}")
                import traceback
                traceback.print_exc()

        db.session.commit()
        print("🎉 SDXL 工作流导入完成！")

if __name__ == '__main__':
    import_workflows()
