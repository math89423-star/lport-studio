#!/usr/bin/env python3
# scripts/link_cloud_templates.py
# 将云端模板关联到参数面单

import sys
import os

backend_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
sys.path.insert(0, backend_dir)

from src import create_app
from src.models.workflow_template import WorkflowTemplate
from src.models.param_schema import ParamSchema
from src.core.extensions import db
from src.utils.logger import global_logger


def main():
    """关联云端模板到参数面单"""
    app = create_app()
    with app.app_context():
        print("\n" + "=" * 60)
        print("关联云端模板到参数面单")
        print("=" * 60 + "\n")

        # 1. 关联 txt2img 模板
        txt2img_template = WorkflowTemplate.query.filter_by(
            target_engine='gpt_image',
            task_type='txt2img',
            is_builtin=True
        ).first()

        txt2img_schema = ParamSchema.query.filter_by(
            engine_type='gpt_image',
            category='txt2img',
            is_builtin=True
        ).first()

        if txt2img_template and txt2img_schema:
            txt2img_template.param_schema_id = txt2img_schema.id
            db.session.commit()
            print(f"✅ txt2img 模板已关联: {txt2img_template.name} -> {txt2img_schema.name}")
        else:
            print(f"⚠️ txt2img 模板或参数面单未找到")

        # 2. 创建或更新 img2img 模板
        img2img_template = WorkflowTemplate.query.filter_by(
            target_engine='gpt_image',
            task_type='img2img',
            is_builtin=True
        ).first()

        img2img_schema = ParamSchema.query.filter_by(
            engine_type='gpt_image',
            category='img2img',
            is_builtin=True
        ).first()

        if not img2img_schema:
            print("❌ img2img 参数面单未找到")
            return

        if img2img_template:
            # 更新现有模板
            img2img_template.param_schema_id = img2img_schema.id
            db.session.commit()
            print(f"✅ img2img 模板已更新: {img2img_template.name} -> {img2img_schema.name}")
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
                param_schema_id=img2img_schema.id,
                icon='✏️',
                is_builtin=True,
                is_published=True,
                is_draft=False,
                min_vram_mb=0,
                estimated_time_sec=20,
            )
            db.session.add(img2img_template)
            db.session.commit()
            print(f"✅ img2img 模板已创建: {img2img_template.name} (ID: {img2img_template.id})")
            print(f"   关联参数面单: {img2img_schema.name} (ID: {img2img_schema.id})")

        print("\n" + "=" * 60)
        print("✅ 关联完成")
        print("=" * 60 + "\n")


if __name__ == '__main__':
    main()
