#!/usr/bin/env python3
# scripts/fix_cloud_templates.py
# 修复云端模板与参数面单的关联

import sys
import os

backend_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
sys.path.insert(0, backend_dir)

from src import create_app
from src.models.workflow_template import WorkflowTemplate
from src.models.param_schema import ParamSchema
from src.core.extensions import db


def main():
    """修复云端模板与参数面单的关联"""
    app = create_app()
    with app.app_context():
        print("\n" + "=" * 60)
        print("修复云端模板与参数面单的关联")
        print("=" * 60 + "\n")

        # 1. 获取参数面单
        txt2img_schema = ParamSchema.query.filter_by(
            engine_type='gpt_image',
            category='txt2img',
            is_builtin=True
        ).first()

        img2img_schema = ParamSchema.query.filter_by(
            engine_type='gpt_image',
            category='img2img',
            is_builtin=True
        ).first()

        if not txt2img_schema or not img2img_schema:
            print("❌ 参数面单未找到，请先运行 init_builtin_param_schemas.py")
            return

        print(f"✅ 找到参数面单:")
        print(f"   - txt2img: {txt2img_schema.name} (ID: {txt2img_schema.id})")
        print(f"   - img2img: {img2img_schema.name} (ID: {img2img_schema.id})")
        print()

        # 2. 处理 txt2img 模板
        txt2img_template = WorkflowTemplate.query.filter_by(
            target_engine='gpt_image',
            task_type='txt2img',
            is_builtin=True
        ).first()

        if txt2img_template:
            # 关联参数面单
            txt2img_schema.workflow_template_id = txt2img_template.id
            txt2img_schema.is_default = True
            db.session.commit()
            print(f"✅ txt2img 模板已关联:")
            print(f"   模板: {txt2img_template.name} (ID: {txt2img_template.id})")
            print(f"   参数面单: {txt2img_schema.name}")
        else:
            print("⚠️ txt2img 模板未找到")
        print()

        # 3. 创建 img2img 模板
        img2img_template = WorkflowTemplate.query.filter_by(
            target_engine='gpt_image',
            task_type='img2img',
            is_builtin=True
        ).first()

        if img2img_template:
            print(f"⚠️ img2img 模板已存在: {img2img_template.name}")
            # 关联参数面单
            img2img_schema.workflow_template_id = img2img_template.id
            img2img_schema.is_default = True
            db.session.commit()
            print(f"✅ 已关联参数面单: {img2img_schema.name}")
        else:
            # 创建新模板
            img2img_template = WorkflowTemplate(
                name='云端图像编辑 (GPT-Image)',
                description='云端 AI 图像编辑（图生图/蒙版编辑），无需本地 GPU',
                engine_scope='cloud',
                media_type='image',
                task_type='img2img',
                target_engine='gpt_image',
                model_family='cloud',
                api_workflow='{}',
                exposed_params='[]',
                icon='✏️',
                is_builtin=True,
                is_published=True,
                is_draft=False,
                min_vram_mb=0,
                estimated_time_sec=20,
            )
            db.session.add(img2img_template)
            db.session.flush()  # 获取 ID

            # 关联参数面单
            img2img_schema.workflow_template_id = img2img_template.id
            img2img_schema.is_default = True
            db.session.commit()

            print(f"✅ img2img 模板已创建:")
            print(f"   模板: {img2img_template.name} (ID: {img2img_template.id})")
            print(f"   参数面单: {img2img_schema.name} (ID: {img2img_schema.id})")
        print()

        # 4. 验证结果
        print("=" * 60)
        print("验证结果")
        print("=" * 60)

        templates = WorkflowTemplate.query.filter_by(is_builtin=True, target_engine='gpt_image').all()
        for t in templates:
            print(f"\n模板: {t.name} ({t.task_type})")
            print(f"  ID: {t.id}")
            print(f"  参数面单数量: {len(t.param_schemas)}")
            for s in t.param_schemas:
                print(f"    - {s.name} (default: {s.is_default})")

        print("\n" + "=" * 60)
        print("✅ 修复完成")
        print("=" * 60 + "\n")


if __name__ == '__main__':
    main()
