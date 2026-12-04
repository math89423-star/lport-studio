"""云端引擎配置 API — 薄路由层，逻辑在 services/cluster/cloud_engine_config_service.py"""
from flask import Blueprint, request, jsonify, abort

from src.models.cloud_engine_config_model import CloudEngineConfig
from src.services.cluster.cloud_engine_config_service import CloudEngineConfigService
from src.services.cluster.cloud_quota_probe import (
    build_novelai_quota,
    probe_quota,
    unavailable_quota,
)

settings_cloud_engine_bp = Blueprint('settings_cloud_engine', __name__)


def _apply_update(config: CloudEngineConfig, data: dict):
    if 'name' in data: config.name = data['name']
    if 'provider' in data: config.provider = data['provider']
    if 'api_key' in data: config.api_key = data['api_key']
    if 'api_base' in data: config.base_url = data['api_base']
    if 'base_url' in data: config.base_url = data['base_url']
    if 'model' in data: config.model_name = data['model']
    if 'model_name' in data: config.model_name = data['model_name']
    if 'default_background' in data: config.default_background = data['default_background']
    if 'default_moderation' in data: config.default_moderation = data['default_moderation']
    if 'enabled' in data: config.is_active = data['enabled']
    if 'is_active' in data: config.is_active = data['is_active']


@settings_cloud_engine_bp.route('/', strict_slashes=False, methods=['GET', 'OPTIONS'])
def get_configs():
    if request.method == 'OPTIONS':
        return jsonify({}), 200
    configs = CloudEngineConfigService.list_all()
    return jsonify({"message": "success", "data": [c.to_dict() for c in configs]}), 200


@settings_cloud_engine_bp.route('/', strict_slashes=False, methods=['POST', 'OPTIONS'])
def create_or_update():
    if request.method == 'OPTIONS':
        return jsonify({}), 200
    data = request.json or {}
    try:
        config = CloudEngineConfig(
            name=data.get('name'),
            provider=data.get('provider', 'gpt_image'),
            api_key=data.get('api_key', ''),
            base_url=data.get('api_base', 'https://api.vectorengine.ai'),
            model_name=data.get('model', 'gpt-image-2'),
            is_active=False,
        )
        CloudEngineConfigService.create(config)
        CloudEngineConfigService.save()
        return jsonify({"message": "success", "data": config.to_dict()}), 201
    except Exception as e:
        CloudEngineConfigService.rollback()
        return jsonify({"error": str(e)}), 500


@settings_cloud_engine_bp.route('/<int:config_id>', methods=['PUT', 'OPTIONS'])
def update_config(config_id):
    if request.method == 'OPTIONS':
        return jsonify({}), 200
    config = CloudEngineConfigService.get_by_id(config_id)
    if not config:
        abort(404)
    try:
        _apply_update(config, request.json or {})
        if config.is_active:
            CloudEngineConfigService.upsert_virtual_gpu(config)
        CloudEngineConfigService.save()
        return jsonify({"message": "success", "data": config.to_dict()}), 200
    except Exception as e:
        CloudEngineConfigService.rollback()
        return jsonify({"error": str(e)}), 500


@settings_cloud_engine_bp.route('/<int:config_id>', methods=['DELETE', 'OPTIONS'])
def delete_config(config_id):
    if request.method == 'OPTIONS':
        return jsonify({}), 200
    config = CloudEngineConfigService.get_by_id(config_id)
    if not config:
        abort(404)
    was_active = config.is_active
    CloudEngineConfigService.delete(config)
    if was_active:
        CloudEngineConfigService.deactivate_virtual_gpu()
    CloudEngineConfigService.save()
    return jsonify({"message": "success"}), 200


@settings_cloud_engine_bp.route('/activate/<int:cfg_id>', methods=['POST'])
def activate_config(cfg_id):
    CloudEngineConfigService.deactivate_all()
    config = CloudEngineConfigService.get_by_id(cfg_id)
    if not config:
        abort(404)
    config.is_active = True
    CloudEngineConfigService.upsert_virtual_gpu(config)
    CloudEngineConfigService.save()
    return jsonify({"message": "activated", "id": cfg_id})


@settings_cloud_engine_bp.route('/test', methods=['POST', 'OPTIONS'])
def test_connection():
    if request.method == 'OPTIONS':
        return jsonify({}), 200
    try:
        data = request.json or {}
        api_key = data.get('api_key')
        base_url = (data.get('api_base') or data.get('base_url') or 'https://api.vectorengine.ai').rstrip('/')
        model = data.get('model') or data.get('model_name') or 'gpt-image-2'
        provider = (data.get('provider') or 'gpt_image').strip().lower()
        # 绘图设置页“用已保存 Key 测试”：前端传 config_id，后端从库取真实 key
        if (not api_key or api_key == '***use-saved***') and data.get('config_id'):
            saved = CloudEngineConfigService.get_by_id(data.get('config_id'))
            if saved:
                api_key = saved.api_key
                if not data.get('api_base') and not data.get('base_url'):
                    base_url = (saved.base_url or base_url).rstrip('/')
                if not data.get('model') and not data.get('model_name'):
                    model = saved.model_name or model
                if not data.get('provider'):
                    provider = (saved.provider or provider).strip().lower()
        if not api_key:
            return jsonify({"message": "error", "error": "缺少必要参数：api_key"}), 400

        # Tsubaki 单独处理：专属生图 API 尚未实测（spec_pending），不发任何网络请求，
        # 零开销。仅校验 key 已填写，配置可先存着。
        if provider == 'tsubaki':
            if not api_key:
                return jsonify({"message": "error", "error": "缺少必要参数：api_key"}), 400
            return jsonify({"message": "success", "data": {
                "status": "saved", "provider": "tsubaki",
                "note": "Tsubaki 专属 API 待实测，配置已保存，生图走保守基线",
                "quota": unavailable_quota("Tsubaki 专属 API 待实测，额度未知"),
            }}), 200

        # NovelAI 单独探测：只读 GET /user/subscription，零扣费。
        # 禁止在此触碰 POST /ai/generate-image 与 /ai/encode-vibe（均扣 Anlas）。
        if provider == 'novelai' or 'novelai.net' in base_url:
            return _test_novelai(api_key, base_url, provider)

        from src.infrastructure.http.client import create_sync_client
        from src.infrastructure.http import CloudEngineError
        with create_sync_client(timeout=10) as client:
            response = client.get(f"{base_url}/v1/models", headers={
                'Accept': 'application/json', 'Authorization': f'Bearer {api_key}',
            })
        if response.status_code == 200:
            models_data = response.json() if response.text else {}
            model_ids = [m.get('id', '') for m in models_data.get('data', [])]
            return jsonify({"message": "success", "data": {
                "status": "connected", "provider": provider,
                "model": model, "model_found": model in model_ids,
                "available_models": len(model_ids),
                "quota": probe_quota(provider, api_key, base_url),
            }}), 200
        if response.status_code == 401:
            return jsonify({"message": "error", "error": "API Key 无效（401 Unauthorized）"}), 200
        return jsonify({"message": "error", "error": f"HTTP {response.status_code}: {response.text[:300]}"}), 200
    except Exception as e:
        return jsonify({"message": "error", "error": f"连接失败: {str(e)}"}), 200


def _test_novelai(api_key: str, base_url: str, provider: str):
    """NovelAI 连通探测 — 只读零扣费。

    只允许 GET /user/subscription（读订阅/余额，不扣费）。
    绝不调用 generate-image / encode-vibe。
    """
    from src.infrastructure.http.client import create_sync_client

    base = (base_url or '').rstrip('/') or 'https://image.novelai.net'
    if 'novelai.net' not in base:
        base = 'https://image.novelai.net'
    try:
        with create_sync_client(timeout=12) as client:
            response = client.get(f"{base}/user/subscription", headers={
                'Accept': 'application/json', 'Authorization': f'Bearer {api_key}',
            })
    except Exception as e:
        return jsonify({"message": "error", "error": f"连接失败: {str(e)}"}), 200
    if response.status_code == 200:
        try:
            sub = response.json() if response.text else {}
        except Exception:
            sub = {}
        # 仅回显订阅档位等非敏感字段，不回显 token
        safe = {}
        if isinstance(sub, dict):
            for k in ('tier', 'active', 'subscription', 'trainingStepsLeft',
                      'trainingStepsLeftUpdatedAt', 'perks'):
                if k in sub:
                    safe[k] = sub[k]
        return jsonify({"message": "success", "data": {
            "status": "connected", "provider": provider or 'novelai',
            "subscription": safe,
            "quota": build_novelai_quota(sub),
        }}), 200
    if response.status_code in (401, 403):
        return jsonify({"message": "error", "error": "Token 无效或过期（401/403）"}), 200
    if response.status_code == 429:
        return jsonify({"message": "error", "error": "被限流（429），稍后重试"}), 200
    return jsonify({"message": "error", "error": f"HTTP {response.status_code}: {response.text[:300]}"}), 200
