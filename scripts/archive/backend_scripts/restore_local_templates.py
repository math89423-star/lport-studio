"""
从 workflows_template/ 目录恢复本地工作流模板和参数单。
"""
import sys, os, json, uuid

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

from src import create_app
from src.models.workflow_template import WorkflowTemplate
from src.models.param_schema import ParamSchema
from src.services.workflow.template_scanner import TemplateScanner
from src.services.workflow.workflow_converter import WorkflowConverter
from src.core.extensions import db
from src.utils.logger import global_logger

TEMPLATE_DIR = os.path.join(os.path.dirname(__file__), '..', 'workflows_template')

def main():
    app = create_app()
    with app.app_context():
        json_files = sorted([
            f for f in os.listdir(TEMPLATE_DIR) if f.endswith('.json') and f != 'manifest.json'
        ])
        print(f"找到 {len(json_files)} 个工作流文件:")
        for f in json_files:
            print(f"  {f}")

        restored = 0
        for filename in json_files:
            filepath = os.path.join(TEMPLATE_DIR, filename)
            try:
                with open(filepath, 'r', encoding='utf-8') as fh:
                    workflow_data = json.load(fh)
            except Exception as e:
                print(f"  ❌ 读取 {filename} 失败: {e}")
                continue

            # Extract template name from filename (remove UUID suffix)
            base_name = filename.replace('.json', '')
            # Try to split by last underscore before UUID
            if '_' in base_name:
                parts = base_name.rsplit('_', 1)
                template_name = parts[0]
            else:
                template_name = base_name

            # Check if already exists
            existing = WorkflowTemplate.query.filter_by(name=template_name).first()
            if existing:
                print(f"  ⏭️ {template_name} 已存在，跳过")
                continue

            # Detect format and scan
            fmt = WorkflowConverter.detect_format(workflow_data)
            api_workflow = workflow_data
            frontend_workflow = None

            if fmt == "frontend":
                # Need to convert — but without a GPU, we can't convert frontend format
                # Most workflow_template files should be API format
                print(f"  ⚠️ {template_name} 是 frontend 格式，需要 GPU 转换，跳过")
                continue

            # Scan the workflow to extract exposed_params
            try:
                scan_result = TemplateScanner.scan(api_workflow, {}, None)
            except Exception as e:
                print(f"  ⚠️ {template_name} 扫描失败: {e}")
                continue

            exposed_params = scan_result.get('suggested_params', [])
            topological_order = TemplateScanner.topological_sort(api_workflow)

            # Guess engine_type from workflow content
            api_str = json.dumps(api_workflow)
            if 'anima' in api_str.lower() or 'Anima' in api_str:
                engine_type = 'anima'
                model_family = 'anima'
            elif 'sdxl' in api_str.lower() or 'SDXL' in api_str.lower():
                engine_type = 'sdxl'
                model_family = 'sdxl'
            elif 'flux' in api_str.lower() or 'Flux' in api_str.lower():
                engine_type = 'flux'
                model_family = 'flux'
            elif 'controlnet' in api_str.lower():
                engine_type = 'sdxl'
                model_family = 'sdxl'
            elif 'upscale' in api_str.lower():
                engine_type = 'sdxl'
                model_family = 'sdxl'
            else:
                engine_type = 'sdxl'
                model_family = 'sdxl'

            # Determine task_type and media_type
            if 'img2img' in template_name.lower() or 'm2m' in template_name.lower() or '编辑' in template_name.lower():
                task_type = 'img2img'
            elif 'upscale' in template_name.lower():
                task_type = 'upscale'
            elif 'controlnet' in template_name.lower():
                task_type = 'controlnet'
            else:
                task_type = 'txt2img'

            # Create WorkflowTemplate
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
                frontend_workflow=json.dumps(frontend_workflow) if frontend_workflow else None,
                topological_order=json.dumps(topological_order),
                exposed_params=json.dumps(exposed_params, ensure_ascii=False),
                requires_image=(task_type in ('img2img', 'controlnet', 'upscale')),
                is_published=True,
                is_draft=False,
                is_builtin=False,
            )
            db.session.add(template)
            db.session.flush()  # Get template.id

            # Create ParamSchema from exposed_params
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
            restored += 1
            print(f"  ✅ {template_name} (engine={engine_type}, task={task_type}, {len(exposed_params)} params)")

        print(f"\n恢复了 {restored} 个本地模板及其参数单")

if __name__ == '__main__':
    main()
