"""
把 workflows_template/ 下的 frontend 格式工作流通过运行中的 ComfyUI 转换为 API 格式并入库。
"""
import sys, os, json, uuid, urllib.request, time

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

from src import create_app
from src.models.workflow_template import WorkflowTemplate
from src.models.param_schema import ParamSchema
from src.services.workflow.template_scanner import TemplateScanner
from src.services.workflow.workflow_converter import WorkflowConverter
from src.core.extensions import db
from src.utils.logger import global_logger

TEMPLATE_DIR = os.path.join(os.path.dirname(__file__), '..', 'workflows_template')
COMFYUI_URL = "http://127.0.0.1:8188"

# 已成功导入的（API 格式，skip）
ALREADY_API = {'ContorlNet-Process', 'Latent-Upscale', 'Pixel-Upscale'}

def main():
    app = create_app()
    with app.app_context():
        json_files = sorted([f for f in os.listdir(TEMPLATE_DIR) if f.endswith('.json')])

        for filename in json_files:
            filepath = os.path.join(TEMPLATE_DIR, filename)
            base_name = filename.replace('.json', '')

            # Extract template name
            if '_' in base_name:
                parts = base_name.rsplit('_', 1)
                template_name = parts[0]
            else:
                template_name = base_name

            if template_name in ALREADY_API:
                continue

            # Already imported?
            existing = WorkflowTemplate.query.filter_by(name=template_name).first()
            if existing:
                print(f"  ⏭️ {template_name} 已存在")
                continue

            with open(filepath, 'r', encoding='utf-8') as fh:
                workflow_data = json.load(fh)

            fmt = WorkflowConverter.detect_format(workflow_data)
            if fmt != "frontend":
                print(f"  ⚠️ {template_name} 不是 frontend 格式 ({fmt})")
                continue

            print(f"  🔄 {template_name} frontend → API ...")

            # Convert via ComfyUI
            try:
                conversion = WorkflowConverter.convert_via_comfyui(workflow_data, COMFYUI_URL)

                if not conversion.get("success"):
                    print(f"    ❌ 转换失败: {conversion.get('error', 'unknown')[:200]}")
                    continue

                api_workflow = conversion["api_workflow"]
            except Exception as e:
                print(f"    ❌ ComfyUI 调用失败: {e}")
                continue

            # Scan params
            try:
                scan_result = TemplateScanner.scan(api_workflow, {}, None)
                exposed_params = scan_result.get('suggested_params', [])
                topo = TemplateScanner.topological_sort(api_workflow)
            except Exception as e:
                print(f"    ❌ 扫描失败: {e}")
                exposed_params = []
                topo = []

            # Guess engine/family
            api_str = json.dumps(api_workflow)
            if 'anima' in api_str.lower():
                engine_type, model_family = 'anima', 'anima'
                task_type = 'txt2img'
            elif 'sdxl' in api_str.lower() or 'SDXL' in api_str.lower():
                engine_type, model_family = 'sdxl', 'sdxl'
                task_type = 'img2img' if ('m2m' in template_name.lower() or 'img2img' in template_name.lower()) else 'txt2img'
            elif 'flux' in api_str.lower():
                engine_type, model_family = 'flux', 'flux'
                task_type = 'img2img'
            else:
                engine_type, model_family = 'sdxl', 'sdxl'
                task_type = 'txt2img'

            # Create template
            template = WorkflowTemplate(
                id=str(uuid.uuid4()),
                name=template_name,
                description=f'从 {filename} 恢复',
                category=task_type,
                engine_scope='local',
                media_type='image',
                task_type=task_type,
                schema_version='1.0.0',
                target_engine=engine_type,
                model_family=model_family,
                api_workflow=json.dumps(api_workflow, ensure_ascii=False),
                frontend_workflow=json.dumps(workflow_data),
                topological_order=json.dumps(topo),
                exposed_params=json.dumps(exposed_params, ensure_ascii=False),
                requires_image=(task_type in ('img2img', 'upscale', 'controlnet')),
                is_published=True,
                is_draft=False,
                is_builtin=False,
            )
            db.session.add(template)
            db.session.flush()

            # Create ParamSchema
            schema = ParamSchema(
                id=str(uuid.uuid4()),
                workflow_template_id=template.id,
                is_default=True,
                name=f'{template_name}_默认参数',
                version='1.0.0',
                engine_type=engine_type,
                fields=json.dumps(exposed_params, ensure_ascii=False),
                is_builtin=False,
                is_published=True,
                category=task_type,
            )
            db.session.add(schema)
            db.session.commit()

            print(f"    ✅ {len(exposed_params)} 参数")

        # Final count
        total = WorkflowTemplate.query.count()
        schemas = ParamSchema.query.count()
        print(f"\n模板: {total} | 参数单: {schemas}")

if __name__ == '__main__':
    main()
