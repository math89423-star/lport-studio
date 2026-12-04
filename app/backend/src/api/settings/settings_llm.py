# backend/app/api/settings/settings_llm.py
# LLM 配置 API — 薄路由层，CRUD 在 services/ai/llm_config_service.py

from flask import Blueprint, request, jsonify, abort

from src.models.config_model import LLMConfig  # 仅用于构造新实例
from src.services.ai.llm_config_service import (
    LLMConfigService, VLM_PROVIDERS, LOCAL_PROVIDERS, DUAL_PROVIDERS, normalize_reasoning_effort,
)

settings_llm_bp = Blueprint('settings_llm', __name__)


@settings_llm_bp.route('/', strict_slashes=False, methods=['GET', 'OPTIONS'])
def get_llm_configs():
    if request.method == 'OPTIONS':
        return jsonify({}), 200
    configs = LLMConfigService.list_all()
    # LLM 端点返回：云端 LLM + 本地模型 + 双用 (opencode)（排除纯云端 VLM，保留本地 llama/ollama）
    llm_configs = [c for c in configs if c.provider not in VLM_PROVIDERS or c.provider in LOCAL_PROVIDERS or c.provider in DUAL_PROVIDERS]
    return jsonify({"message": "success", "data": [c.to_dict() for c in llm_configs]}), 200


@settings_llm_bp.route('/', strict_slashes=False, methods=['POST', 'OPTIONS'])
def create_or_update_llm_config():
    if request.method == 'OPTIONS':
        return jsonify({}), 200
    data = request.json
    try:
        config = LLMConfig(
            name=data.get('name', 'New LLM Config'),
            provider=data.get('provider', 'custom'),
            provider_name=data.get('provider_name', ''),
            api_key=data.get('api_key', ''),
            base_url=data.get('base_url') or data.get('api_base', ''),
            model_name=data.get('model_name') or data.get('model', ''),
            vlm_resize_max_dim=data.get('vlm_resize_max_dim'),
            token_budget_cap=data.get('token_budget_cap'),
            reasoning_effort=normalize_reasoning_effort(data.get('reasoning_effort')),
            context_window=data.get('context_window'),
            llama_command=data.get('llama_command', ''),
            is_active=False,
        )
        LLMConfigService.create(config)
        LLMConfigService.save()
        return jsonify({"message": "success", "data": config.to_dict()}), 201
    except Exception as e:
        LLMConfigService.rollback()
        return jsonify({"error": str(e)}), 500


@settings_llm_bp.route('/<int:config_id>', methods=['PUT', 'OPTIONS'])
def update_llm_config(config_id):
    if request.method == 'OPTIONS':
        return jsonify({}), 200
    config = LLMConfigService.get_by_id(config_id)
    if not config:
        return jsonify({"error": "Config not found"}), 404
    data = request.json
    try:
        if 'name' in data: config.name = data['name']
        if 'provider' in data: config.provider = data['provider']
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
        if 'reasoning_effort' in data: config.reasoning_effort = normalize_reasoning_effort(data['reasoning_effort'])
        if 'context_window' in data: config.context_window = data['context_window']
        if 'llama_command' in data: config.llama_command = data['llama_command']
        LLMConfigService.save()
        return jsonify({"message": "success", "data": config.to_dict()}), 200
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@settings_llm_bp.route('/<int:config_id>', methods=['DELETE', 'OPTIONS'])
def delete_llm_config(config_id):
    if request.method == 'OPTIONS':
        return jsonify({}), 200
    config = LLMConfigService.get_by_id(config_id)
    if not config:
        return jsonify({"error": "Config not found"}), 404
    LLMConfigService.delete(config)
    LLMConfigService.save()
    return jsonify({"message": "success"}), 200


@settings_llm_bp.route('/<int:cfg_id>/default', methods=['POST'])
def activate_llm_config(cfg_id):
    config = LLMConfigService.get_by_id(cfg_id)
    if not config:
        abort(404)
    LLMConfigService.activate(config)
    LLMConfigService.save()
    return jsonify({"message": "activated", "id": cfg_id})


@settings_llm_bp.route('/<int:cfg_id>/deactivate', methods=['POST'])
def deactivate_llm_config(cfg_id):
    config = LLMConfigService.get_by_id(cfg_id)
    if not config:
        abort(404)
    LLMConfigService.deactivate(config)
    LLMConfigService.save()
    return jsonify({"message": "deactivated", "id": cfg_id})


@settings_llm_bp.route('/test', methods=['POST', 'OPTIONS'])
def test_llm_connection():
    if request.method == 'OPTIONS':
        return jsonify({}), 200
    try:
        import json as json_lib
        import urllib.request
        import uuid as uuid_lib
        from src.services.ai.llm_provider_catalog import (
            ProviderFetchError, sanitize_api_params, opencode_auth_headers, opencode_test_path,
        )

        data = request.json
        api_key = data.get('api_key', '')
        base_url = data.get('api_base') or data.get('base_url', '')
        model_name = data.get('model') or data.get('model_name', '')
        provider = (data.get('provider') or '').lower()

        # 掩码/空 Key 回落库里已存值：前端编辑态 key 栏是掩码占位，直接测会拿掩码当 Key。
        # 优先 config_id 指定行，其次任意激活配置；顺带补齐空 base/model。
        if not api_key or api_key == '••••••••':
            stored = None
            cfg_id = data.get('config_id')
            if cfg_id:
                from src.services.ai.llm_config_service import LLMConfigService
                stored = LLMConfigService.get_by_id(cfg_id)
            if stored is None:
                from src.services.ai.llm_config_service import LLMConfigService
                stored = LLMConfigService.get_active()
            if stored is not None:
                api_key = stored.api_key
                if not base_url:
                    base_url = stored.base_url
                if not model_name:
                    model_name = stored.model_name

        try:
            api_key, base_url, model_name = sanitize_api_params(api_key, base_url, model_name)
        except ProviderFetchError as e:
            return jsonify({"message": "error", "error": str(e)}), 400
        if provider not in LOCAL_PROVIDERS and not api_key:
            return jsonify({"message": "error", "error": "缺少必要参数：api_key"}), 400

        base = base_url.rstrip('/')
        headers = {"Content-Type": "application/json"}
        if provider == 'ollama':
            test_url = f"{base}/api/chat"
            test_payload = {"model": model_name, "messages": [{"role": "user", "content": "test"}], "stream": False, "options": {"num_predict": 5}}
        elif provider == 'opencode':
            # 与 llm_client 同规则：按模型前缀选网关端点 + 会话头（防 MissingSessionID）
            path = opencode_test_path(model_name)
            test_url = f"{base}{path}"
            if path == '/responses':
                test_payload = {"model": model_name, "input": "test"}
            elif path == '/messages':
                test_payload = {"model": model_name, "max_tokens": 5, "messages": [{"role": "user", "content": "test"}]}
            else:
                test_payload = {"model": model_name, "messages": [{"role": "user", "content": "test"}], "max_tokens": 5}
            # 按端点选鉴权头（/messages 只认 x-api-key，其余只认 Bearer）
            headers.update(opencode_auth_headers(path, api_key))
            headers["User-Agent"] = "Mozilla/5.0 L-Port-TextWS/0.1"
            headers["x-opencode-session"] = "lport-test-" + uuid_lib.uuid4().hex[:12]
        else:
            if api_key:
                headers["Authorization"] = f"Bearer {api_key}"
            test_url = f"{base}/chat/completions" if base.endswith('/v1') else f"{base}/v1/chat/completions"
            test_payload = {"model": model_name, "messages": [{"role": "user", "content": "test"}], "max_tokens": 5}

        req = urllib.request.Request(test_url, data=json_lib.dumps(test_payload).encode('utf-8'), headers=headers, method="POST")
        response = urllib.request.urlopen(req, timeout=10)
        raw = response.read().decode('utf-8')
        try:
            response_data = json_lib.loads(raw)
        except Exception:
            response_data = {"raw": raw[:500]}
        return jsonify({"message": "success", "data": {"status": "connected", "model": model_name, "response": response_data}}), 200
    except urllib.error.HTTPError as e:
        error_body = e.read().decode('utf-8') if e.fp else str(e)
        return jsonify({"message": "error", "error": f"HTTP {e.code}: {error_body}"}), 200
    except Exception as e:
        return jsonify({"message": "error", "error": f"连接失败: {str(e)}"}), 200

@settings_llm_bp.route('/models', methods=['POST', 'OPTIONS'])
def fetch_provider_models():
    """实时拉取供应商模型列表 。

    Body: {provider, api_key?, base_url?, config_id?}
    Returns: {"message": "success", "data": {"provider": ..., "models": [{id, context_window}]}}
    """
    if request.method == 'OPTIONS':
        return jsonify({}), 200
    from src.services.ai.llm_provider_catalog import ProviderFetchError, fetch_models, sanitize_api_params

    data = request.json or {}
    provider = (data.get('provider') or '').strip()
    if not provider:
        return jsonify({"message": "error", "error": "缺少必要参数：provider"}), 400

    api_key = data.get('api_key') or ''
    base_url = data.get('base_url') or ''
    # 编辑态 key 栏是掩码/留空 → 回落该配置已存 Key（与 /test 端点同口径）
    if (not api_key or api_key == '••••••••') and data.get('config_id'):
        stored = LLMConfigService.get_by_id(data.get('config_id'))
        if stored is not None:
            api_key = stored.api_key or ''
            if not base_url:
                base_url = stored.base_url or ''

    try:
        api_key, base_url, _ = sanitize_api_params(api_key, base_url, 'models')
        models = fetch_models(
            provider,
            api_key=api_key,
            base_url_override=base_url,
        )
        return jsonify({"message": "success", "data": {"provider": provider, "models": models}}), 200
    except ProviderFetchError as e:
        return jsonify({"message": "error", "error": str(e)}), 200
    except Exception as e:
        return jsonify({"message": "error", "error": f"拉取失败: {str(e)}"}), 500
