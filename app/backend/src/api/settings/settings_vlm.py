# backend/app/api/settings/settings_vlm.py
# VLM 配置 API — 与 LLM 同表但独立端点，仅返回 VLM provider

from flask import Blueprint, request, jsonify, abort

from src.models.config_model import LLMConfig
from src.services.ai.llm_config_service import LLMConfigService, VLM_PROVIDERS, LOCAL_PROVIDERS

settings_vlm_bp = Blueprint('settings_vlm', __name__)


@settings_vlm_bp.route('/', strict_slashes=False, methods=['GET', 'OPTIONS'])
def get_vlm_configs():
    if request.method == 'OPTIONS':
        return jsonify({}), 200
    all_configs = LLMConfigService.list_all()
    vlm_configs = [c for c in all_configs if c.provider in VLM_PROVIDERS]
    return jsonify({"message": "success", "data": [c.to_dict() for c in vlm_configs]}), 200


@settings_vlm_bp.route('/', strict_slashes=False, methods=['POST', 'OPTIONS'])
def create_vlm_config():
    if request.method == 'OPTIONS':
        return jsonify({}), 200
    data = request.json
    # 强制 provider 为 VLM 类型
    provider = data.get('provider', 'gpt4v')
    if provider not in VLM_PROVIDERS:
        provider = 'gpt4v'
    try:
        config = LLMConfig(
            name=data.get('name', 'New VLM Config'),
            provider=provider,
            provider_name=data.get('provider_name', ''),
            api_key=data.get('api_key', ''),
            base_url=data.get('base_url') or data.get('api_base', ''),
            model_name=data.get('model_name') or data.get('model', ''),
            vlm_resize_max_dim=data.get('vlm_resize_max_dim'),
            token_budget_cap=data.get('token_budget_cap'),
            llama_command=data.get('llama_command', ''),
            is_active=False,
        )
        LLMConfigService.create(config)
        LLMConfigService.save()
        return jsonify({"message": "success", "data": config.to_dict()}), 201
    except Exception as e:
        LLMConfigService.rollback()
        return jsonify({"error": str(e)}), 500


@settings_vlm_bp.route('/<int:config_id>', methods=['PUT', 'OPTIONS'])
def update_vlm_config(config_id):
    if request.method == 'OPTIONS':
        return jsonify({}), 200
    config = LLMConfigService.get_by_id(config_id)
    if not config:
        return jsonify({"error": "Config not found"}), 404
    data = request.json
    try:
        if 'name' in data: config.name = data['name']
        if 'provider' in data:
            provider = data['provider']
            if provider in VLM_PROVIDERS:
                config.provider = provider
        if 'provider_name' in data: config.provider_name = data['provider_name']
        if 'api_key' in data and data['api_key'] and data['api_key'] != '••••••••':
            config.api_key = data['api_key']  # 仅非掩码非空值才写入 (保护原密钥)
        if 'base_url' in data: config.base_url = data['base_url']
        elif 'api_base' in data: config.base_url = data['api_base']
        if 'model_name' in data: config.model_name = data['model_name']
        elif 'model' in data: config.model_name = data['model']
        if 'is_active' in data: config.is_active = data['is_active']
        elif 'enabled' in data: config.is_active = data['enabled']
        if 'vlm_resize_max_dim' in data: config.vlm_resize_max_dim = data['vlm_resize_max_dim']
        if 'token_budget_cap' in data: config.token_budget_cap = data['token_budget_cap']
        if 'llama_command' in data: config.llama_command = data['llama_command']
        LLMConfigService.save()
        return jsonify({"message": "success", "data": config.to_dict()}), 200
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@settings_vlm_bp.route('/<int:config_id>', methods=['DELETE', 'OPTIONS'])
def delete_vlm_config(config_id):
    if request.method == 'OPTIONS':
        return jsonify({}), 200
    config = LLMConfigService.get_by_id(config_id)
    if not config:
        return jsonify({"error": "Config not found"}), 404
    LLMConfigService.delete(config)
    LLMConfigService.save()
    return jsonify({"message": "success"}), 200


@settings_vlm_bp.route('/<int:cfg_id>/default', methods=['POST'])
def activate_vlm_config(cfg_id):
    config = LLMConfigService.get_by_id(cfg_id)
    if not config:
        abort(404)
    LLMConfigService.activate(config)
    LLMConfigService.save()
    return jsonify({"message": "activated", "id": cfg_id})


@settings_vlm_bp.route('/<int:cfg_id>/deactivate', methods=['POST'])
def deactivate_vlm_config(cfg_id):
    config = LLMConfigService.get_by_id(cfg_id)
    if not config:
        abort(404)
    LLMConfigService.deactivate(config)
    LLMConfigService.save()
    return jsonify({"message": "deactivated", "id": cfg_id})


@settings_vlm_bp.route('/test', methods=['POST', 'OPTIONS'])
def test_vlm_connection():
    if request.method == 'OPTIONS':
        return jsonify({}), 200
    try:
        import json as json_lib
        import urllib.request
        import uuid as uuid_lib

        data = request.json
        api_key = data.get('api_key', '')
        base_url = data.get('api_base') or data.get('base_url', '')
        model_name = data.get('model') or data.get('model_name', '')
        provider = (data.get('provider') or '').lower()

        # 掩码/空 Key 回落库里已存值：前端编辑态 key 栏是掩码占位，直接测会拿掩码当 Key。
        # 优先 config_id 指定行，其次本 lane 激活配置；顺带补齐空 base/model。
        if not api_key or api_key == '••••••••':
            stored = None
            cfg_id = data.get('config_id')
            if cfg_id:
                stored = LLMConfigService.get_by_id(cfg_id)
            if stored is None:
                stored = LLMConfigService.get_active_vlm_config()
            if stored is not None:
                api_key = stored.api_key
                if not base_url:
                    base_url = stored.base_url
                if not model_name:
                    model_name = stored.model_name

        from src.services.ai.llm_provider_catalog import ProviderFetchError, sanitize_api_params
        try:
            api_key, base_url, model_name = sanitize_api_params(api_key, base_url, model_name)
        except ProviderFetchError as e:
            return jsonify({"message": "error", "error": str(e)}), 400
        if provider not in LOCAL_PROVIDERS and not api_key:
            return jsonify({"message": "error", "error": "缺少必要参数：api_key"}), 400

        base = base_url.rstrip('/')
        if provider == 'ollama':
            test_url = f"{base}/api/chat"
            test_payload = {"model": model_name, "messages": [{"role": "user", "content": "test"}], "stream": False, "options": {"num_predict": 5}}
            headers = {"Content-Type": "application/json"}
        elif provider == 'opencode':
            # 与插件 llm_client 同规则: 按模型前缀选原生端点
            # (/responses 模型收图走 input_image, 无需强制 /chat/completions)
            from src.services.ai.llm_provider_catalog import opencode_auth_headers, opencode_test_path
            path = opencode_test_path(model_name)
            test_url = f"{base}{path}"
            if path == '/responses':
                test_payload = {"model": model_name, "input": "test"}
            elif path == '/messages':
                test_payload = {"model": model_name, "max_tokens": 5, "messages": [{"role": "user", "content": "test"}]}
            else:
                test_payload = {"model": model_name, "messages": [{"role": "user", "content": "test"}], "max_tokens": 5}
            headers = {"Content-Type": "application/json"}
            # 按端点选鉴权头（/messages 只认 x-api-key，其余只认 Bearer）
            headers.update(opencode_auth_headers(path, api_key))
            headers["User-Agent"] = "Mozilla/5.0 L-Port-TextWS/0.1"
            headers["x-opencode-session"] = "lport-test-" + uuid_lib.uuid4().hex[:12]
        else:
            test_url = f"{base}/chat/completions" if base.endswith('/v1') else f"{base}/v1/chat/completions"
            test_payload = {"model": model_name, "messages": [{"role": "user", "content": "test"}], "max_tokens": 5}
            headers = {"Content-Type": "application/json"}
            if api_key:
                headers["Authorization"] = f"Bearer {api_key}"

        req = urllib.request.Request(test_url, data=json_lib.dumps(test_payload).encode('utf-8'), headers=headers, method="POST")
        response = urllib.request.urlopen(req, timeout=10)
        response_data = json_lib.loads(response.read().decode('utf-8'))
        return jsonify({"message": "success", "data": {"status": "connected", "model": model_name, "response": response_data}}), 200
    except urllib.error.HTTPError as e:
        error_body = e.read().decode('utf-8') if e.fp else str(e)
        return jsonify({"message": "error", "error": f"HTTP {e.code}: {error_body}"}), 200
    except Exception as e:
        return jsonify({"message": "error", "error": f"连接失败: {str(e)}"}), 200
