# backend/app/api/system/telemetry.py
# 监控大盘专属，探针请求和心跳监控
#
# 旧定位"GPU 实例 = ComfyUI 实例"的世界观已失效。新定位下引擎健康度应以"引擎"为单位
# （非 GPU 为单位），云端本地一视同仁。此模块保留仅供管线任务分发参考，待引擎健康度
# 仪表盘重建后移除。新代码请勿扩展此模块。

from flask import Blueprint, jsonify, request
import urllib.request
import json
import logging
from src.utils.hardware import HardwareMonitor, get_gpu_info
from src.core.config import Config
from src.services.cluster.gpu_config_service import GPUConfigService
from src.services.cluster.health_watchdog import GPUWatchdog
from src.utils.hmac_auth import sign_request
from src.infrastructure.deployment import get_deployment_context

logger = logging.getLogger(__name__)
telemetry_bp = Blueprint('telemetry', __name__)

def get_remote_comfyui_stats(gpu_url):
    try:
        req = urllib.request.Request(f"{gpu_url}/lport/api/telemetry", headers=sign_request())
        probe_data = json.loads(urllib.request.urlopen(req, timeout=2).read())
        return {
            "status": "online", "ram_percent": probe_data["ram"]["percent"],
            "ram_used_gb": probe_data["ram"]["used_gb"], "ram_total_gb": probe_data["ram"]["total_gb"],
            "gpus": probe_data["gpus"] 
        }
    except Exception:
        try:
            data = json.loads(urllib.request.urlopen(urllib.request.Request(f"{gpu_url}/system_stats"), timeout=2).read())
            sys_info = data.get("system", {})
            ram_total, ram_free = sys_info.get("ram_total", 0), sys_info.get("ram_free", 0)
            gpu_stats = [{
                "name": dev.get("name", "Remote GPU"),
                "vram_percent": round(((dev.get("vram_total", 0) - dev.get("vram_free", 0)) / dev.get("vram_total", 1)) * 100, 1),
                "vram_used_gb": round((dev.get("vram_total", 0) - dev.get("vram_free", 0)) / (1024**3), 2),
                "vram_total_gb": round(dev.get("vram_total", 0) / (1024**3), 2)
            } for dev in data.get("devices", [])]
            return {"status": "online", "ram_percent": round(((ram_total - ram_free) / (ram_total or 1)) * 100, 1), "gpus": gpu_stats}
        except Exception as e:
            return {"status": "offline", "error": str(e)}
        
# 专供 desktop 模式使用的本地硬件探测接口
@telemetry_bp.route('/local', methods=['GET', 'OPTIONS'])
def get_local_hardware_info():
    if request.method == 'OPTIONS':
        return jsonify({}), 200

    context = get_deployment_context()
    if context.get_deployment_mode() != 'desktop':
        return jsonify({"error": "仅 desktop 模式可用"}), 403

    info = get_gpu_info()
    return jsonify({
        "message": "success",
        "data": info
    }), 200

@telemetry_bp.route('/monitor', methods=['GET'])
def monitor():
    context = get_deployment_context()
    local_stats = HardwareMonitor.get_local_stats()
    if context.get_deployment_mode() == 'desktop':
        return jsonify({"message": "success", "data": {"master_node_status": local_stats, "render_nodes": {"Local Engine": {"status": "online"}}}})

    snapshot = GPUWatchdog.get_snapshot()
    # 只返回真实的本地探针，排除云端图像的虚拟 GPUConfig
    remote_stats = {gpu.name: {"status": snapshot.get(gpu.id, {}).get("status", "offline")} for gpu in GPUConfigService.list_all()}
    return jsonify({"message": "success", "data": {"master_node_status": local_stats, "render_nodes": remote_stats}})

@telemetry_bp.route('/gpu_status', methods=['GET'])
def get_realtime_gpu_status():
    context = get_deployment_context()
    if context.get_deployment_mode() == 'desktop': return jsonify({"message": "success", "data": {"0": {"status": "online", "description": "内置引擎"}}})
    return jsonify({"message": "success", "data": GPUWatchdog.get_snapshot()})

@telemetry_bp.route('/gpu_stats', methods=['GET'])
def get_gpu_stats():
    context = get_deployment_context()
    if context.get_deployment_mode() == 'desktop': return jsonify({"message": "success", "data": {"status": "online", "gpus": [{"name": "Local GPU", "vram_percent": 0}]}})
    gpu_id = request.args.get('gpu_id')
    gpu = GPUConfigService.get_by_id(int(gpu_id)) if gpu_id and gpu_id.isdigit() else GPUConfigService.get_first_active()
    if not gpu: return jsonify({"message": "warning", "error": "未找到可用 GPU 节点"}), 404
    return jsonify({"message": "success", "data": get_remote_comfyui_stats(gpu.url)})

@telemetry_bp.route('/environment_snapshot', methods=['GET'])
def get_environment_snapshot():
    from src.services.cluster.telemetry_service import TelemetryService
    context = get_deployment_context()
    gpu_snapshot = GPUWatchdog.get_snapshot() if context.get_deployment_mode() == 'server' else {"0": {"status": "online"}}
    tasks_data = TelemetryService.get_recent_tasks(limit=5)
    return jsonify({"message": "success", "data": {"gpus": gpu_snapshot, "recent_tasks": tasks_data}})

@telemetry_bp.route('/knowledge_graph', methods=['GET'])
def get_knowledge_graph():
    from src.services.ai.knowledge_service import KnowledgeService
    return jsonify({"message": "success", "data": KnowledgeService.build_knowledge_graph()})


