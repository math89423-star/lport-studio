# backend/app/api/settings/settings_gpu.py
# 算力节点专属

import urllib.request
import json

from src.models.config_model import GPUConfig  # 仅用于构造新实例
from src.services.cluster.gpu_config_service import GPUConfigService
from src.core.config import Config
from flask import Blueprint, request, jsonify, abort
from src.infrastructure.deployment import get_deployment_context
from src.utils.logger import global_logger

settings_gpu_bp = Blueprint('settings_gpu', __name__)

# 移除 403 拦截，彻底接管数据库持久化，加入宽容斜杠匹配
@settings_gpu_bp.route('/', strict_slashes=False, methods=['GET', 'OPTIONS'])
def get_gpu_configs():
    if request.method == 'OPTIONS': return jsonify({}), 200

    try:
        context = get_deployment_context()
        # 如果是 desktop 模式，确保有且仅有一个本地内置引擎
        if context.get_deployment_mode() == 'desktop':
            if GPUConfigService.count() == 0:
                new_cfg = GPUConfig(name="L-Port 桌面内置引擎", url=Config.DEFAULT_LOCAL_COMFYUI_URL, engine_type="comfyui", is_active=True)
                GPUConfigService.create(new_cfg)
                GPUConfigService.save()

        gpu_objects = GPUConfigService.list_all()
        configs = [c.to_dict() for c in gpu_objects]

        # 🌟 从 health_watchdog 获取实时状态信息
        from src.services.cluster.health_watchdog import GPUWatchdog
        from src.services.cluster.probe_service import ProbeService
        status_snapshot = GPUWatchdog.get_snapshot()

        # 合并状态信息到配置中
        for cfg, gpu_obj in zip(configs, gpu_objects):
            gpu_id = cfg['id']
            status_info = status_snapshot.get(gpu_id, {})

            # 添加分离的状态字段
            cfg['status'] = status_info.get('status', 'offline')
            cfg['gpu_status'] = status_info.get('gpu_status', 'offline')
            cfg['comfyui_status'] = status_info.get('comfyui_status', 'offline')
            cfg['queue_depth'] = status_info.get('queue_depth', 0)
            cfg['last_heartbeat'] = status_info.get('last_seen', cfg.get('last_seen'))

            # Host 可达：TCP 连通优先，防火墙丢包时降级检查磁盘路径
            cfg['host_reachable'] = (
                ProbeService._check_host_reachable(cfg['url'])
                or ProbeService._check_disk_accessible(gpu_obj)
            )

        # 调试信息：记录每个探针的健康状态
        for cfg in configs:
            global_logger.debug(f"探针 [{cfg['name']}] - gpu_status: {cfg.get('gpu_status')}, comfyui_status: {cfg.get('comfyui_status')}, is_active: {cfg['is_active']}")

        # 务必把 deployment_mode 传给前端，前端 GpuPanel.vue 才能触发锁定样式！
        return jsonify({
            "message": "success",
            "app_mode": context.get_deployment_mode(),
            "data": configs
        })
    except Exception as e:
        global_logger.error(f"[ERROR] 获取 GPU 配置失败: {e}", exc_info=True)
        return jsonify({"error": str(e)}), 500

@settings_gpu_bp.route('/', strict_slashes=False, methods=['POST', 'OPTIONS'])
def create_gpu_config():
    if request.method == 'OPTIONS': return jsonify({}), 200
    data = request.json
    url = data.get('url', '').rstrip('/')

    if not url:
        return jsonify({"error": "URL 不能为空"}), 400

    # 🆕 验证连通性（不阻止保存，仅记录状态）
    connectivity_status = 'unknown'
    connectivity_message = ''
    try:
        from src.infrastructure.adapters.engine import AdapterFactory
        adapter = AdapterFactory.get_adapter(data.get('engine_type', 'comfyui'))
        ping_result = adapter.ping(url)

        if ping_result.get('status') == 'online':
            connectivity_status = 'online'
            connectivity_message = 'ComfyUI 实例在线'
        else:
            connectivity_status = 'offline'
            connectivity_message = f"ComfyUI 实例离线: {ping_result.get('error', '未知错误')}"
            global_logger.warning(f"创建 GPU 配置时连通性检查失败: {connectivity_message}")
    except Exception as e:
        connectivity_status = 'offline'
        connectivity_message = f"连通性验证失败: {str(e)}"
        global_logger.warning(f"创建 GPU 配置时连通性验证异常: {e}")

    new_cfg = GPUConfig(
        name=data.get('name', '未命名节点'),
        url=url,
        engine_type=data.get('engine_type', 'comfyui'),
        description=data.get('description', ''),
        models_path=data.get('models_path'),
        custom_nodes_path=data.get('custom_nodes_path')
    )
    GPUConfigService.create(new_cfg)
    GPUConfigService.save()

    # 🆕 立即触发资产扫描（仅在在线时）
    if connectivity_status == 'online':
        try:
            from src.services.cluster.asset_scanner import AssetScanner
            AssetScanner.scan_gpu_assets(new_cfg.id)
        except Exception as e:
            global_logger.warning(f"创建后资产扫描失败: {e}")

    response_data = new_cfg.to_dict()
    response_data['connectivity_status'] = connectivity_status
    response_data['connectivity_message'] = connectivity_message

    return jsonify({
        "message": "success",
        "data": response_data,
        "warning": connectivity_message if connectivity_status == 'offline' else None
    }), 201

@settings_gpu_bp.route('/<int:cfg_id>', methods=['PUT', 'OPTIONS'])
def update_gpu_config(cfg_id):
    if request.method == 'OPTIONS': return jsonify({}), 200
    cfg = GPUConfigService.get_by_id(cfg_id) or abort(404)
    data = request.json

    # 检测 URL 是否变更
    url_changed = False
    connectivity_status = 'unknown'
    connectivity_message = ''
    new_url = data.get('url', cfg.url).rstrip('/')
    if new_url != cfg.url:
        url_changed = True

        # 🆕 验证新 URL 的连通性（不阻止保存，仅记录状态）
        try:
            from src.infrastructure.adapters.engine import AdapterFactory
            engine_type = data.get('engine_type', cfg.engine_type)
            adapter = AdapterFactory.get_adapter(engine_type)
            ping_result = adapter.ping(new_url)

            if ping_result.get('status') == 'online':
                connectivity_status = 'online'
                connectivity_message = 'ComfyUI 实例在线'
            else:
                connectivity_status = 'offline'
                connectivity_message = f"ComfyUI 实例离线: {ping_result.get('error', '未知错误')}"
                global_logger.warning(f"更新 GPU 配置时连通性检查失败: {connectivity_message}")
        except Exception as e:
            connectivity_status = 'offline'
            connectivity_message = f"连通性验证失败: {str(e)}"
            global_logger.warning(f"更新 GPU 配置时连通性验证异常: {e}")

    # 检测路径是否变更
    paths_changed = (
        data.get('models_path') != cfg.models_path or
        data.get('custom_nodes_path') != cfg.custom_nodes_path
    )

    cfg.name = data.get('name', cfg.name)
    cfg.url = new_url
    cfg.engine_type = data.get('engine_type', cfg.engine_type)
    cfg.description = data.get('description', cfg.description)
    cfg.models_path = data.get('models_path')
    cfg.custom_nodes_path = data.get('custom_nodes_path')
    GPUConfigService.save()

    # 🆕 如果 URL 或路径变更，触发资产重扫（仅在在线时）
    if (url_changed or paths_changed) and connectivity_status == 'online':
        try:
            from src.services.cluster.asset_scanner import AssetScanner
            AssetScanner.scan_gpu_assets(cfg.id)
        except Exception as e:
            global_logger.warning(f"更新后资产扫描失败: {e}")

    response_data = cfg.to_dict()
    if url_changed:
        response_data['connectivity_status'] = connectivity_status
        response_data['connectivity_message'] = connectivity_message

    return jsonify({
        "message": "success",
        "data": response_data,
        "warning": connectivity_message if url_changed and connectivity_status == 'offline' else None
    })

@settings_gpu_bp.route('/<int:cfg_id>', methods=['DELETE', 'OPTIONS'])
def delete_gpu_config(cfg_id):
    if request.method == 'OPTIONS': return jsonify({}), 200
    cfg = GPUConfigService.get_by_id(cfg_id) or abort(404)
    GPUConfigService.delete(cfg)
    GPUConfigService.save()
    return jsonify({"message": "deleted"})

@settings_gpu_bp.route('/activate/<int:cfg_id>', methods=['POST', 'OPTIONS'])
def activate_gpu_config(cfg_id):
    if request.method == 'OPTIONS': return jsonify({}), 200
    cfg = GPUConfigService.get_by_id(cfg_id) or abort(404)
    cfg.is_active = not getattr(cfg, 'is_active', False)
    GPUConfigService.save()
    return jsonify({"message": "success", "id": cfg_id, "is_active": cfg.is_active})

@settings_gpu_bp.route('/set-default/<int:cfg_id>', methods=['POST', 'OPTIONS'])
def set_default_gpu_config(cfg_id):
    if request.method == 'OPTIONS': return jsonify({}), 200

    cfg = GPUConfigService.set_default(cfg_id)
    if not cfg or cfg.engine_type != 'comfyui':
        return jsonify({"error": "只能将 ComfyUI 类型的实例设为默认"}), 400
    GPUConfigService.save()

    return jsonify({"message": "success", "id": cfg_id, "is_default": True})

# 兼容旧版 UI 的节点检查
def extract_strict_assets(object_info, exact_param_keys):
    assets = set()
    for node_data in object_info.values():
        for input_category in ["required", "optional"]:
            inputs = node_data.get("input", {}).get(input_category, {})
            for key, val in inputs.items():
                if key in exact_param_keys and isinstance(val, list) and len(val) > 0 and isinstance(val[0], list):
                    assets.update([str(c).replace('\\', '/') for c in val[0]])
    return list(assets)

@settings_gpu_bp.route('/check-nodes', methods=['POST', 'OPTIONS'])
def check_workflow_nodes():
    if request.method == 'OPTIONS': return jsonify({}), 200
    data = request.json
    gpu_url, workflow_json = data.get('gpu_url'), data.get('workflow') 
    if not gpu_url or not workflow_json: return jsonify({"error": "缺少参数"}), 400

    try:
        req = urllib.request.Request(f"{gpu_url}/object_info")
        object_info = json.loads(urllib.request.urlopen(req, timeout=5).read())
    except Exception as e:
        return jsonify({"error": f"无法连接目标 GPU: {e}"}), 500

    installed_nodes = list(object_info.keys())
    available_ckpts = extract_strict_assets(object_info, ["ckpt_name"])
    available_loras = extract_strict_assets(object_info, ["lora_name"])
    available_cns = extract_strict_assets(object_info, ["control_net_name", "control_net"])

    required_nodes, missing_models = set(), set()
    for node in workflow_json.values():
        if isinstance(node, dict) and 'class_type' in node:
            required_nodes.add(node['class_type'])
            for key, val in node.get("inputs", {}).items():
                if not isinstance(val, str): continue
                norm_val = val.replace('\\', '/')
                if key == "ckpt_name" and norm_val not in available_ckpts: missing_models.add(f"Checkpoint: {val}")
                elif key == "lora_name" and norm_val not in available_loras: missing_models.add(f"Lora: {val}")
                elif key in ["control_net_name", "control_net"] and norm_val not in available_cns: missing_models.add(f"ControlNet: {val}")

    missing_nodes = [n for n in required_nodes if n not in installed_nodes]
    return jsonify({"all_present": not missing_nodes and not missing_models, "missing_nodes": missing_nodes, "missing_models": list(missing_models)})