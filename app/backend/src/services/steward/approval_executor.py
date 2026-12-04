"""Steward 审批执行器 — 只处理已批准的写操作。"""

from __future__ import annotations

import json
from typing import Any

from src.models.steward import StewardApproval
from src.services.steward.download_service import StewardDownloadService
from src.services.steward.environment_service import StewardEnvironmentService
from src.services.steward.comfy_control_service import StewardComfyControlService
from src.services.steward.host_process_service import StewardHostProcessControlService
from src.services.steward.llama_control_service import StewardLlamaControlService
from src.services.steward.model_delete_service import StewardModelDeletionService
from src.services.steward.plugin_service import StewardPluginService
from src.services.steward.workflow_service import StewardWorkflowService


class StewardApprovalExecutor:
    @staticmethod
    def execute(approval: StewardApproval) -> dict[str, Any]:
        args = json.loads(approval.args_json or '{}')
        tool = approval.tool_name

        if tool == 'model_download_request':
            return StewardDownloadService.create_job(approval, args)
        if tool == 'model_delete_request':
            return StewardModelDeletionService.execute(args, approval.token)
        if tool == 'file_ops':
            from src.services.steward.file_service import StewardFileService
            return StewardFileService.execute(
                args.get('operation') or '',
                args.get('root') or 'models',
                args.get('path') or '',
                destination_root=args.get('destination_root'),
                destination=args.get('destination') or '',
                content=args.get('content') or '',
                recursive=bool(args.get('recursive')),
                overwrite=bool(args.get('overwrite')),
                exist_ok=bool(args.get('exist_ok', True)),
            )
        if tool == 'model_cover_set':
            from src.services.steward.asset_cover_service import StewardAssetCoverService
            return StewardAssetCoverService.set_cover(
                args.get('model_filename') or '',
                args.get('image_path') or '',
            )
        if tool == 'workflow_register_request':
            return StewardWorkflowService.register(args)
        if tool == 'workflow_rescan_request':
            return StewardWorkflowService.rescan(args)
        if tool == 'config_update_request':
            return StewardEnvironmentService.apply_gpu_config(args)
        if tool == 'host_service_control_request':
            service = (args.get('service') or 'comfyui').strip().lower()
            action = args.get('action') or ''
            if service == 'llama':
                return StewardLlamaControlService.execute(action)
            if service == 'comfyui':
                return StewardComfyControlService.execute(
                    args.get('gpu_id'),
                    action,
                    bool(args.get('force')),
                )
            raise ValueError(f'不支持的服务: {service}')
        if tool == 'host_process_stop_request':
            return StewardHostProcessControlService.stop(
                int(args.get('pid') or 0),
                args.get('name') or '',
                args.get('reason') or '',
            )
        if tool == 'comfy_node_control_request':
            return StewardComfyControlService.execute(
                args.get('gpu_id'),
                args.get('action') or '',
                bool(args.get('force')),
            )
        if tool == 'plugin_install_request':
            return StewardPluginService.install(args.get('spec') or '', bool(args.get('risk_ack')))
        if tool == 'plugin_toggle_request':
            return StewardPluginService.set_enabled(args.get('name') or '', bool(args.get('enabled')))
        if tool == 'plugin_remove_request':
            return StewardPluginService.remove(args.get('name') or '')
        if tool == 'skill_toggle_request':
            return StewardPluginService.set_skill_enabled(args.get('name') or '', bool(args.get('enabled')))
        if tool == 'skill_install_request':
            from src.services.steward.skill_package_service import SkillPackageService
            return SkillPackageService.install_upload(args.get('upload_id') or '', args.get('name') or '')
        if tool == 'skill_remove_request':
            from src.services.steward.skill_package_service import SkillPackageService
            return SkillPackageService.delete_skill(args.get('name') or '')
        raise ValueError(f'未知的写工具: {tool}')
