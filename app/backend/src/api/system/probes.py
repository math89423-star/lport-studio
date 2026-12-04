# backend/app/api/system/probes.py
# 探针管理 API — 薄路由层，业务逻辑在 services/cluster/probe_service.py

from flask import Blueprint, jsonify, request

from src.services.cluster.gpu_config_service import GPUConfigService
from src.services.cluster.probe_service import ProbeService
from src.services.cluster.health_watchdog import GPUWatchdog
from src.infrastructure.deployment import get_deployment_context

probes_bp = Blueprint('probes', __name__)


# ── 探针列表 / 详情 ──────────────────────────────────────

@probes_bp.route('/', methods=['GET', 'OPTIONS'])
def get_probes():
    if request.method == 'OPTIONS':
        return jsonify({}), 200
    try:
        gpus = GPUConfigService.list_all()
        snapshot = GPUWatchdog.get_snapshot()
        return jsonify({"message": "success", "probes": ProbeService.build_probes_list(gpus, snapshot)}), 200
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@probes_bp.route('/<probe_id>', methods=['GET', 'OPTIONS'])
def get_probe(probe_id):
    if request.method == 'OPTIONS':
        return jsonify({}), 200
    try:
        gpu = GPUConfigService.get_by_id(int(probe_id))
        if not gpu:
            return jsonify({"error": "Probe not found"}), 404
        snapshot = GPUWatchdog.get_snapshot()
        return jsonify({"message": "success", "data": ProbeService.build_probe_detail(gpu, snapshot)}), 200
    except Exception as e:
        return jsonify({"error": str(e)}), 500


# ── ComfyUI 生命周期 ─────────────────────────────────────

@probes_bp.route('/<probe_id>/comfyui/start', methods=['POST', 'OPTIONS'])
def start_comfyui(probe_id):
    if request.method == 'OPTIONS':
        return jsonify({}), 200
    try:
        from src.utils.logger import global_logger
        gpu = GPUConfigService.get_by_id(int(probe_id))
        if not gpu:
            return jsonify({"error": "找不到目标 GPU 节点"}), 404
        data = request.get_json() or {}
        result = ProbeService.start_comfyui(gpu, data.get('args', None))
        global_logger.info(f"✅ [Daemon] 成功启动 ComfyUI: {gpu.name}")
        return jsonify({"message": "success", "data": {"message": f"【{gpu.name}】ComfyUI 启动指令已下发", "details": result}}), 200
    except Exception as e:
        return jsonify({"message": "error", "error": f"启动失败: {str(e)}"}), 500


@probes_bp.route('/<probe_id>/comfyui/stop', methods=['POST', 'OPTIONS'])
def stop_comfyui(probe_id):
    if request.method == 'OPTIONS':
        return jsonify({}), 200
    try:
        from src.utils.logger import global_logger
        gpu = GPUConfigService.get_by_id(int(probe_id))
        if not gpu:
            return jsonify({"error": "找不到目标 GPU 节点"}), 404
        result = ProbeService.stop_comfyui(gpu)
        global_logger.info(f"✅ [Daemon] 成功关闭 ComfyUI: {gpu.name}")
        return jsonify({"message": "success", "data": {"message": f"【{gpu.name}】ComfyUI 关闭指令已下发", "details": result}}), 200
    except Exception as e:
        return jsonify({"message": "error", "error": f"关闭失败: {str(e)}"}), 500
