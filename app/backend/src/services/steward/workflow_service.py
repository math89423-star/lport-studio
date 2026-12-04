"""Steward 工作流诊断、注册与重扫。

架构硬线：Agent 永远只看参数面单、缺失节点、缺失模型和警告，不把
class_type / 连线 / 完整 workflow JSON 返回给 LLM。完整 JSON 只在服务端
解析，注册后落库。
"""

from __future__ import annotations

import json
import os
import re
import urllib.request
from typing import Any, Optional

from src.core.config import Config
from src.models.param_schema import ParamSchema
from src.models.workflow_template import WorkflowTemplate
from src.services.cluster.asset_service import AssetService
from src.services.gpu_service import GPUService
from src.services.workflow.template_crud_service import TemplateCRUDService
from src.services.workflow.template_scanner import TemplateScanner
from src.services.workflow.workflow_converter import WorkflowConverter
from src.utils.logger import global_logger


_MAX_WORKFLOW_CHARS = 2 * 1024 * 1024


def _safe_text(value: Any, limit: int = 120) -> str:
    return str(value or '')[:limit]


class StewardWorkflowService:
    @staticmethod
    def _asset_map(gpu) -> dict:
        """把节点缓存里的 {path,size} 条目归一化成纯路径列表。

        TemplateScanner 只认字符串路径；直接把 dict 传进去会把整个字典
        repr 当成文件名，导致明明存在的模型被误报缺失。
        """
        raw = gpu.get_cached_assets() if gpu else {}
        normalized: dict[str, Any] = {}
        if not isinstance(raw, dict):
            return normalized
        for category, items in raw.items():
            if category == 'custom_nodes' or not isinstance(items, list):
                continue
            paths = []
            for item in items:
                path = item.get('path') if isinstance(item, dict) else item
                if path:
                    paths.append(str(path))
            normalized[category] = paths
        return normalized

    @staticmethod
    def _load_object_info(gpu) -> dict:
        base = (gpu.url or '').rstrip('/')
        try:
            req = urllib.request.Request(f'{base}/object_info', headers={'User-Agent': 'L-Port-Steward/1.0'})
            with urllib.request.urlopen(req, timeout=8.0) as resp:
                data = json.loads(resp.read().decode('utf-8', errors='replace'))
                return data if isinstance(data, dict) else {}
        except Exception as exc:
            global_logger.warning(f'⚠️ [Steward] 获取 object_info 失败: {exc}')
            return {}

    @staticmethod
    def _parse_workflow(workflow_json: str) -> dict:
        if not workflow_json:
            raise ValueError('workflow_json 不能为空')
        if len(workflow_json) > _MAX_WORKFLOW_CHARS:
            raise ValueError('工作流 JSON 超过 2MB 上限')
        try:
            data = json.loads(workflow_json)
        except json.JSONDecodeError as exc:
            raise ValueError(f'工作流 JSON 解析失败: {exc}') from exc
        if not isinstance(data, dict):
            raise ValueError('工作流 JSON 顶层必须是对象')
        return data

    @staticmethod
    def _prepare_workflow(workflow_input: dict, gpu) -> tuple[dict, Optional[dict], dict]:
        fmt = WorkflowConverter.detect_format(workflow_input)
        object_info = StewardWorkflowService._load_object_info(gpu)
        if fmt == 'api':
            return workflow_input, None, object_info
        if fmt == 'frontend':
            result = WorkflowConverter.convert_via_comfyui(workflow_input, gpu.url, object_info)
            if not result.get('success') or not result.get('api_workflow'):
                raise ValueError(f'前端工作流转换失败: {result.get("error", "未知错误")}')
            return result['api_workflow'], workflow_input, object_info
        raise ValueError('无法识别工作流格式：需要 ComfyUI API 格式或前端格式')

    @staticmethod
    def _summarize_scan(scan: dict, *, fmt: str, node_count: int, template_id: Optional[str] = None) -> dict:
        params = scan.get('suggested_params') or []
        # 只返回参数面单摘要，绝不回传 workflow_json。
        param_summary = []
        for p in params[:30]:
            if not isinstance(p, dict):
                continue
            param_summary.append({
                'key': _safe_text(p.get('key'), 80),
                'label': _safe_text(p.get('label'), 80),
                'type': _safe_text(p.get('type'), 20),
                'default': p.get('default'),
                'node_id': _safe_text(p.get('node_id'), 20),
                'node_class': _safe_text(p.get('node_class'), 60),
            })
        return {
            'template_id': template_id,
            'format': fmt,
            'node_count': node_count,
            'param_count': len(params),
            'params': param_summary,
            'requires_image': bool(scan.get('requires_image')),
            'missing_models': [str(x)[:160] for x in (scan.get('missing_models') or [])][:20],
            'missing_nodes': [str(x)[:80] for x in (scan.get('missing_nodes') or [])][:20],
            'warnings': [str(x)[:160] for x in (scan.get('warnings') or [])][:10],
            'ready': not bool(scan.get('missing_nodes')),
        }

    @staticmethod
    def inspect(template_id: Optional[str] = None, workflow_json: Optional[str] = None) -> dict[str, Any]:
        gpu = GPUService.get_active_gpu()
        if not gpu:
            raise ValueError('没有可用的本地 ComfyUI 节点')

        if template_id:
            template = TemplateCRUDService.get_by_id(template_id)
            if not template:
                raise ValueError(f'模板 {template_id} 不存在')
            api_workflow = template._parse_json(template.api_workflow) or {}
            if not isinstance(api_workflow, dict) or not api_workflow:
                raise ValueError('模板没有可解析的 API 工作流')
            scan = TemplateScanner.scan(api_workflow, StewardWorkflowService._asset_map(gpu), StewardWorkflowService._load_object_info(gpu))
            return StewardWorkflowService._summarize_scan(
                scan, fmt='api', node_count=len(api_workflow), template_id=template.id
            ) | {
                'name': template.name,
                'engine_scope': template.engine_scope,
                'model_family': template.model_family,
                'min_vram_mb': template.min_vram_mb,
                'estimated_time_sec': template.estimated_time_sec,
                'success_rate': template.success_rate,
            }

        if not workflow_json:
            raise ValueError('template_id 和 workflow_json 至少提供一个')
        workflow_input = StewardWorkflowService._parse_workflow(workflow_json)
        api_workflow, frontend_workflow, object_info = StewardWorkflowService._prepare_workflow(workflow_input, gpu)
        scan = TemplateScanner.scan(api_workflow, StewardWorkflowService._asset_map(gpu), object_info)
        fmt = 'frontend' if frontend_workflow else 'api'
        return StewardWorkflowService._summarize_scan(scan, fmt=fmt, node_count=len(api_workflow))

    @staticmethod
    def register(args: dict[str, Any]) -> dict[str, Any]:
        name = (args.get('name') or '').strip()
        if not name:
            raise ValueError('模板名称不能为空')
        if len(name) > 100:
            raise ValueError('模板名称超过 100 字符')
        category = re.sub(r'[^a-zA-Z0-9_\-\u4e00-\u9fff]', '', (args.get('category') or 'steward'))
        task_type = (args.get('task_type') or 'txt2img').strip() or 'txt2img'
        if len(task_type) > 30:
            raise ValueError('task_type 超过 30 字符')

        gpu = GPUService.get_active_gpu()
        if not gpu:
            raise ValueError('没有可用的本地 ComfyUI 节点')
        workflow_input = StewardWorkflowService._parse_workflow(args.get('workflow_json') or '')
        api_workflow, frontend_workflow, object_info = StewardWorkflowService._prepare_workflow(workflow_input, gpu)
        scan = TemplateScanner.scan(api_workflow, StewardWorkflowService._asset_map(gpu), object_info)
        if scan.get('missing_nodes'):
            raise ValueError(
                '工作流包含未安装节点，拒绝注册：' + '、'.join(str(x) for x in scan['missing_nodes'][:8])
            )

        template = WorkflowTemplate(
            name=name,
            description=(args.get('description') or '')[:1000],
            category=category or 'steward',
            icon='◈',
            engine_scope='local',
            media_type='image',
            task_type=task_type,
            target_engine='comfyui',
            api_workflow=json.dumps(api_workflow, ensure_ascii=False),
            frontend_workflow=json.dumps(frontend_workflow, ensure_ascii=False) if frontend_workflow else None,
            topological_order=json.dumps(TemplateScanner.topological_sort(api_workflow), ensure_ascii=False),
            requires_image=bool(scan.get('requires_image')),
            is_published=True,
            is_draft=False,
        )
        TemplateCRUDService.create(template)
        TemplateCRUDService.flush()

        fields = scan.get('suggested_params') or []
        if fields:
            TemplateCRUDService.add_schema(ParamSchema(
                name=f'{template.name}_默认参数',
                workflow_template_id=template.id,
                is_default=True,
                engine_type='comfyui',
                fields=json.dumps(fields, ensure_ascii=False),
                category=category or 'steward',
                is_published=True,
            ))
        TemplateCRUDService.save()

        # 保留物理备份，和模板管理现有行为一致；失败不阻断注册。
        try:
            os.makedirs(Config.TEMPLATE_DIR, exist_ok=True)
            safe_name = re.sub(r'[\\/*?:"<>|]', '', template.name)
            path = os.path.join(Config.TEMPLATE_DIR, f'{safe_name}_{template.id[:8]}.json')
            with open(path, 'w', encoding='utf-8') as handle:
                json.dump(frontend_workflow or api_workflow, handle, ensure_ascii=False, indent=2)
        except Exception as exc:
            global_logger.warning(f'⚠️ [Steward] 模板物理备份失败: {exc}')

        return {
            'template_id': template.id,
            'name': template.name,
            'param_count': len(fields),
            'missing_models': scan.get('missing_models') or [],
            'warnings': scan.get('warnings') or [],
            'requires_image': bool(scan.get('requires_image')),
        }

    @staticmethod
    def rescan(args: dict[str, Any]) -> dict[str, Any]:
        template_id = (args.get('template_id') or '').strip()
        template = TemplateCRUDService.get_by_id(template_id)
        if not template:
            raise ValueError(f'模板 {template_id} 不存在')
        gpu = GPUService.get_active_gpu()
        if not gpu:
            raise ValueError('没有可用的本地 ComfyUI 节点')
        api_workflow = template._parse_json(template.api_workflow) or {}
        scan = TemplateScanner.scan(api_workflow, StewardWorkflowService._asset_map(gpu), StewardWorkflowService._load_object_info(gpu))
        fields = scan.get('suggested_params') or []
        schema = template.get_default_schema()
        if schema:
            schema.fields = json.dumps(fields, ensure_ascii=False)
            try:
                schema.version = f'{float(schema.version or "1.0") + 0.1:.1f}'
            except (TypeError, ValueError):
                schema.version = '1.1'
        elif fields:
            TemplateCRUDService.add_schema(ParamSchema(
                name=f'{template.name}_默认参数',
                workflow_template_id=template.id,
                is_default=True,
                engine_type='comfyui',
                fields=json.dumps(fields, ensure_ascii=False),
                category=template.category or 'steward',
                is_published=template.is_published,
            ))
        TemplateCRUDService.save()
        return {
            'template_id': template.id,
            'name': template.name,
            'param_count': len(fields),
            'missing_models': scan.get('missing_models') or [],
            'missing_nodes': scan.get('missing_nodes') or [],
            'warnings': scan.get('warnings') or [],
        }
