# backend/scripts/migrate_templates.py
import os
import sys
import json

# 将 backend 根目录加入系统路径，确保能顺利导入 app 模块
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

from app import create_app 
from src.core.extensions import db
from src.models.workflow_template import WorkflowTemplate
from src.services.workflow.template_scanner import TemplateScanner

LEGACY_TEMPLATES = [
    {
        "filename": "Txt2Img-Core.json",
        "name": "文生图（标准）",
        "description": "从文字描述生成图片，支持模型和 LoRA 选择",
        "category": "txt2img",
        "icon": "🎨",
        "requires_image": False,
        "min_vram_mb": 4000,
        "estimated_time_sec": 20
    },
    {
        "filename": "Img2Img-Core.json",
        "name": "图生图（标准）",
        "description": "基于参考图重新生成，支持风格迁移和细节增强",
        "category": "img2img",
        "icon": "🖼️",
        "requires_image": True,
        "min_vram_mb": 5000,
        "estimated_time_sec": 25
    },
    {
        "filename": "Pixel-Upscale.json",
        "name": "像素放大",
        "description": "使用 AI 模型将图片放大至更高分辨率",
        "category": "upscale",
        "icon": "📐",
        "requires_image": True,
        "min_vram_mb": 3000,
        "estimated_time_sec": 15
    },
    {
        "filename": "Latent-Upscale.json",
        "name": "潜空间高清修复",
        "description": "在潜空间中放大并重绘细节，画质更优",
        "category": "upscale",
        "icon": "✨",
        "requires_image": True,
        "min_vram_mb": 6000,
        "estimated_time_sec": 35
    },
    {
        "filename": "ContorlNet-Process.json",
        "name": "ControlNet 预处理",
        "description": "提取参考图的深度/边缘/骨骼信息",
        "category": "preprocess",
        "icon": "🔬",
        "requires_image": True,
        "min_vram_mb": 3000,
        "estimated_time_sec": 10
    }
]

def migrate():
    # 初始化 Flask App 上下文
    app = create_app()
    with app.app_context():
        print("🚀 开始执行遗留模板迁移任务...")
        
        # 定位模板文件夹 (向上一级找到 workflows_template 目录)
        base_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
        template_dir = os.path.join(base_dir, 'workflows_template')
        
        for spec in LEGACY_TEMPLATES:
            # 防重处理，如果数据库里已经有了，就跳过
            existing = WorkflowTemplate.query.filter_by(name=spec["name"]).first()
            if existing:
                print(f"⏩ 模板 [{spec['name']}] 已存在，跳过。")
                continue

            file_path = os.path.join(template_dir, spec["filename"])
            if not os.path.exists(file_path):
                print(f"❌ 找不到文件: {file_path}")
                continue

            try:
                # 读取旧的 JSON
                with open(file_path, 'r', encoding='utf-8') as f:
                    raw_workflow = json.load(f)

                # 自动扫描，提取条码 (exposed_params)
                scan_result = TemplateScanner.scan(raw_workflow)

                # 注册入库
                template = WorkflowTemplate(
                    name=spec["name"],
                    description=spec["description"],
                    category=spec["category"],
                    icon=spec["icon"],
                    base_workflow=json.dumps(raw_workflow, ensure_ascii=False),
                    exposed_params=json.dumps(scan_result["suggested_params"], ensure_ascii=False),
                    requires_image=spec["requires_image"],
                    min_vram_mb=spec["min_vram_mb"],
                    estimated_time_sec=spec["estimated_time_sec"],
                    is_published=True,  # 内置模板直接发布上线
                    sort_order=LEGACY_TEMPLATES.index(spec)
                )
                db.session.add(template)
                
                print(f"✅ 成功导入: [{spec['name']}]")
                print(f"   └─ 发现 {len(scan_result['suggested_params'])} 个可控参数旋钮")
                
            except Exception as e:
                print(f"❌ 导入 [{spec['name']}] 时发生崩溃: {str(e)}")

        db.session.commit()
        print("🎉 所有模板迁移任务执行完毕！")

if __name__ == '__main__':
    migrate()