# backend/app/api/system/assets.py
# 模型资产管理 API — 薄路由层，业务逻辑在 services/cluster/asset_service.py

import json
import os
import logging

from flask import Blueprint, jsonify, request

from src.core.config import Config
from src.services.cluster.gpu_config_service import GPUConfigService
from src.services.cluster.asset_service import AssetService
from src.services.cluster.health_watchdog import GPUWatchdog
from src.infrastructure.deployment import get_deployment_context

logger = logging.getLogger(__name__)
assets_bp = Blueprint('assets', __name__)


# ── 资产扫描 ──────────────────────────────────────────────

@assets_bp.route('/refresh', methods=['POST', 'OPTIONS'])
def refresh_assets():
    if request.method == 'OPTIONS':
        return jsonify({}), 200
    try:
        from src.services.cluster.asset_scanner import AssetScanner
        from src.utils.logger import global_logger
        gpu_id = request.json.get('gpu_id') if request.json else None
        if gpu_id:
            global_logger.info(f"🔄 手动触发资产刷新，GPU ID: {gpu_id}")
            AssetScanner.scan_gpu_assets(int(gpu_id))
            return jsonify({"message": "success", "data": "资产刷新完成"}), 200
        gpus = GPUConfigService.list_all()
        global_logger.info(f"🔄 手动触发全局资产刷新，共 {len(gpus)} 个探针")
        for gpu in gpus:
            AssetScanner.scan_gpu_assets(gpu.id)
        return jsonify({"message": "success", "data": f"已刷新 {len(gpus)} 个探针的资产"}), 200
    except Exception as e:
        logger.error(f"刷新资产失败: {e}", exc_info=True)
        return jsonify({"message": "error", "error": str(e)}), 500


@assets_bp.route('/sync/', methods=['POST', 'OPTIONS'])
def sync_assets():
    if request.method == 'OPTIONS':
        return jsonify({}), 200
    try:
        from src.services.cluster.asset_scanner import AssetScanner
        from src.utils.logger import global_logger
        data = request.json or {}
        if 'asset_id' in data and 'target_probe_id' in data:
            global_logger.info(f"🔄 资产同步请求: asset_id={data['asset_id']}")
            return jsonify({"message": "success", "task_id": f"sync_{data['asset_id']}_{data['target_probe_id']}"}), 200
        probe_ids = data.get('probe_ids', [])
        if probe_ids:
            for probe_id in probe_ids:
                AssetScanner.scan_gpu_assets(int(probe_id))
            return jsonify({"message": "success", "data": f"已同步 {len(probe_ids)} 个探针的资产"}), 200
        gpus = GPUConfigService.list_active()
        for gpu in gpus:
            AssetScanner.scan_gpu_assets(gpu.id)
        return jsonify({"message": "success", "data": f"已同步 {len(gpus)} 个探针的资产"}), 200
    except Exception as e:
        logger.error(f"同步资产失败: {e}", exc_info=True)
        return jsonify({"message": "error", "error": str(e)}), 500


# ── 资产查询 ──────────────────────────────────────────────

@assets_bp.route('/', methods=['GET', 'OPTIONS'])
def get_global_assets():
    if request.method == 'OPTIONS':
        return jsonify({}), 200
    snapshot = GPUWatchdog.get_snapshot()
    gpus = GPUConfigService.list_all()
    result = AssetService.build_federated_assets(gpus, snapshot)
    return jsonify({"message": "success", "data": result})


@assets_bp.route('/by-probe/', methods=['GET', 'OPTIONS'])
def get_assets_by_probe():
    if request.method == 'OPTIONS':
        return jsonify({}), 200
    snapshot = GPUWatchdog.get_snapshot()
    gpus = GPUConfigService.list_active()
    return jsonify({"message": "success", "probes": AssetService.build_probe_assets(gpus, snapshot)})


@assets_bp.route('/models', methods=['GET'])
def get_models():
    gpu_id = request.args.get('gpu_id')
    result = AssetService.get_federated_models(int(gpu_id) if gpu_id and gpu_id.isdigit() else None)
    return jsonify({"message": "success", "data": result["data"], "gpu_map": result["gpu_map"]})


@assets_bp.route('/custom_nodes', methods=['GET'])
def get_custom_nodes():
    gpu_id = request.args.get('gpu_id')
    data = AssetService.get_federated_custom_nodes(int(gpu_id) if gpu_id and gpu_id.isdigit() else None)
    return jsonify({"message": "success", "data": data})


@assets_bp.route('/comfy_nodes_schema', methods=['GET'])
def get_comfy_nodes_schema():
    try:
        result = AssetService.fetch_comfyui_schema()
        return jsonify(result)
    except ValueError:
        return jsonify({"error": "No active GPU"}), 503
    except Exception as e:
        return jsonify({"error": str(e)}), 500


# ── 路径管理 ──────────────────────────────────────────────

@assets_bp.route('/gpu/<int:gpu_id>/asset_paths', methods=['POST'])
def update_gpu_asset_paths(gpu_id):
    context = get_deployment_context()
    if context.get_deployment_mode() == 'desktop':
        return jsonify({"error": "当前处于桌面模式 (desktop)，物理挂载管理已被屏蔽"}), 403
    gpu = GPUConfigService.get_by_id(gpu_id)
    if not gpu:
        return jsonify({"error": "not found"}), 404
    req_data = request.json or {}
    gpu.asset_search_paths = json.dumps(req_data.get("paths", req_data), ensure_ascii=False)
    GPUWatchdog.set_assets_synced(gpu_id, False)
    GPUConfigService.save(gpu)
    return jsonify({"message": "success", "data": "路径已更新，即将开始离线扫描"})


@assets_bp.route('/workflow/<filename>', methods=['GET'])
def get_workflow(filename):
    try:
        filepath = os.path.join(Config.TEMPLATE_DIR, os.path.basename(filename))
        with open(filepath, 'r', encoding='utf-8') as f:
            return jsonify({"message": "success", "data": json.load(f)})
    except Exception as e:
        return jsonify({"error": str(e)}), 500
