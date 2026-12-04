"""LLM 供应商预设目录 + 模型列表拉取归一化 。

职责:
- PROVIDER_PRESETS: 供应商连接预设 (纯常量)
- CONTEXT_WINDOW_KNOWN: 常见模型上下文窗口知识表 (API 元数据缺失时的兜底)
- fetch_models: 服务端代理拉取模型列表 (实时拉取裁定)
- normalize_models_payload / match_context_window: 纯函数, 可单测

设计约束:
- 零新依赖 (urllib, 与 settings_llm.py /test 端点同风格)
- api_key 仅用于本次上游请求, 不落日志
"""
from __future__ import annotations

import json
import urllib.request
from typing import Any

# ── 供应商预设目录 ──
# protocol: openai (GET {base}/models, Bearer) | opencode Go 网关 (同上但鉴权走 x-api-key)
#         | ollama (GET /api/tags 免key) | anthropic (GET {base}/models, x-api-key)
PROVIDER_PRESETS: dict[str, dict[str, Any]] = {
    'deepseek': {
        'name': 'DeepSeek',
        'protocol': 'openai',
        'base_url': 'https://api.deepseek.com/v1',
        'requires_key': True,
    },
    'openrouter': {
        'name': 'OpenRouter',
        'protocol': 'openai',
        'base_url': 'https://openrouter.ai/api/v1',
        'requires_key': True,
        # OpenRouter /models 自带 context_length 元数据 — 窗口匹配第一优先级
    },
    'openai_compatible': {
        'name': 'OpenAI 兼容 (自定义)',
        'protocol': 'openai',
        'base_url': '',  # 用户必须提供 base_url
        'requires_key': True,
    },
    'moonshot': {
        'name': 'Moonshot AI (Kimi)',
        'protocol': 'openai',
        'base_url': 'https://api.moonshot.cn/v1',
        'requires_key': True,
    },
    'siliconflow': {
        'name': 'SiliconFlow 硅基流动',
        'protocol': 'openai',
        'base_url': 'https://api.siliconflow.cn/v1',
        'requires_key': True,
    },
    'groq': {
        'name': 'Groq',
        'protocol': 'openai',
        'base_url': 'https://api.groq.com/openai/v1',
        'requires_key': True,
    },
    'opencode': {
        'name': 'opencode Go 网关',
        'protocol': 'openai',
        'base_url': 'https://opencode.ai/zen/go/v1',
        'requires_key': True,
        # 网关 /models 对 Authorization: Bearer 一律回 401 Invalid credential（真 Key 亦然），
        # 只认 x-api-key → 该供应商走 x-api-key 鉴权
        'auth': 'x-api-key',
    },
    'ollama': {
        'name': 'Ollama (本地)',
        'protocol': 'ollama',
        'base_url': 'http://localhost:11434',
        'requires_key': False,
    },
    'anthropic': {
        'name': 'Anthropic Claude',
        'protocol': 'anthropic',
        'base_url': 'https://api.anthropic.com/v1',
        'requires_key': True,
    },
}

# ── 上下文窗口知识表 (兜底): 模型 id 子串 → token 数 ──
# API 返回的显式元数据 (如 OpenRouter context_length) 永远优先于本表。
CONTEXT_WINDOW_KNOWN: list[tuple[str, int]] = [
    ('deepseek-chat', 131072),
    ('deepseek-reasoner', 131072),
    ('gpt-4o-mini', 128000),
    ('gpt-4o', 128000),
    ('gpt-4-turbo', 128000),
    ('gpt-4.1', 1047576),
    ('gpt-3.5-turbo', 16385),
    ('kimi-k2', 131072),
    ('moonshot-v1-8k', 8192),
    ('moonshot-v1-32k', 32768),
    ('moonshot-v1-128k', 131072),
    ('llama-3.3-70b', 131072),
    ('llama-3.1-70b', 131072),
    ('qwen2.5-72b', 32768),
    ('qwen3-235b', 131072),
]


def match_context_window(model_id: str, api_hint: int | None = None) -> int | None:
    """窗口匹配: API 显式元数据优先 → 知识表子串匹配 → None (未知不编造)。"""
    if api_hint and api_hint > 0:
        return int(api_hint)
    mid = (model_id or '').lower()
    for fragment, window in CONTEXT_WINDOW_KNOWN:
        if fragment in mid:
            return window
    return None


def normalize_models_payload(protocol: str, payload: dict[str, Any]) -> list[dict[str, Any]]:
    """把各协议的原始响应归一化为 [{id, context_window}]。

    - openai: {"data": [{"id": ..., "context_length"?: n}]}  (context_length 为 OpenRouter 扩展)
    - anthropic: {"data": [{"id": ...}]}
    - ollama: {"models": [{"name": ...}]}
    """
    models: list[dict[str, Any]] = []
    if protocol == 'ollama':
        for entry in payload.get('models') or []:
            name = entry.get('name') if isinstance(entry, dict) else None
            if name:
                models.append({'id': name, 'context_window': match_context_window(name)})
        return models
    # openai / anthropic 共用 data[].id 形状
    for entry in payload.get('data') or []:
        if not isinstance(entry, dict):
            continue
        mid = entry.get('id')
        if not mid:
            continue
        models.append({
            'id': mid,
            'context_window': match_context_window(mid, entry.get('context_length')),
        })
    return models


class ProviderFetchError(Exception):
    """上游拉取失败 (网络/鉴权/协议), message 面向用户可直接展示。"""


# ── opencode Go 网关 ──
# base 与 Suli llm.py 同源: https://opencode.ai/docs/go。
OPENCODE_BASE = 'https://opencode.ai/zen/go/v1'


def opencode_test_path(model_id: str) -> str:
    """网关端点映射。 canonical 实现见 llm_client._opencode_path, 此处为测试接口的轻量镜像。

    muse-spark/grok-/gpt- → /responses; minimax-/qwen → /messages; 其余 → /chat/completions。
    opencode-go/ 前缀先剥离（与调用层一致）。
    """
    import re as _re
    m = _re.sub(r'^opencode-go/', '', (model_id or '')).lower()
    if m.startswith(('muse-spark', 'grok-', 'gpt-')):
        return '/responses'
    if m.startswith(('minimax-', 'qwen')):
        return '/messages'
    return '/chat/completions'


def opencode_auth_headers(path: str, api_key: str) -> dict:
    """opencode Go 网关鉴权头 — **按端点不同**。

    | 端点                | Authorization: Bearer | x-api-key |
    |---------------------|-----------------------|-----------|
    | /messages           | 401 Go requires a credential | ✅ 200 |
    | /chat/completions   | ✅ 200                 | 401       |
    | /responses          | ✅ 200                 | 401       |

    同一个 key（`oc_sk_…`）在两条路上一条通一条不通 —— 不是凭证失效，是网关按端点认不同的头。
    minimax-*/qwen* 走 /messages（Anthropic 协议），必须带 x-api-key；
    其余 /responses、/chat/completions（OpenAI 协议）必须带 Bearer。

    传 path 而非 model_id：调用方可能因「带图」把 /messages 强改道 /chat/completions
    （见 llm_client 的 image 分支），此时必须按**实际端点**选头。
    """
    key = (api_key or "").strip()
    if not key:
        return {}
    if path == "/messages":
        return {"x-api-key": key}
    return {"Authorization": f"Bearer {key}"}


def _first_non_ascii(s: str) -> tuple[int, str] | None:
    """返回首个非 ASCII 字符的 (下标, 该字符及后 5 个字符的脱敏片段)。

    非 ASCII 必然不是 Key/URL 的合法成分，直接展示无泄密风险。
    """
    for i, ch in enumerate(s):
        if ord(ch) > 127:
            return i, s[i:i + 6]
    return None


def sanitize_api_params(api_key: str = '', base_url: str = '', model: str = '') -> tuple[str, str, str]:
    """测试/拉取前清洗入参。urllib 以 latin-1 编码 URL 与请求头, 非 ASCII 会直接炸
    ('latin-1' codec can't encode ...), 在这里转成面向用户的中文报错。

    - 首尾空白一律 strip; Key 内部不允许空白
    - api_key / base_url 必须 ASCII; model 只进 JSON body, 不限制
    """
    key = (api_key or '').strip()
    base = (base_url or '').strip()
    name = (model or '').strip()
    if not base or not name:
        raise ProviderFetchError('缺少必要参数：api_base, model')
    if any(ch.isspace() for ch in key):
        raise ProviderFetchError('API Key 含空白字符，请重新复制纯 Key（首尾空格已自动去除，中间不应有空格/换行）')
    bad = _first_non_ascii(key)
    if bad:
        idx, frag = bad
        raise ProviderFetchError(
            f'API Key 第 {idx + 1} 位起含非 ASCII 字符『{frag}』（可能是中文/全角符号），'
            f'Key 全长 {len(key)} 位，请删掉该段后重新粘贴纯英文 Key')
    bad = _first_non_ascii(base)
    if bad:
        idx, frag = bad
        raise ProviderFetchError(
            f'Base URL 第 {idx + 1} 位起含非 ASCII 字符『{frag}』，请检查地址')
    return key, base, name


def fetch_models(provider: str, api_key: str = '', base_url_override: str = '') -> list[dict[str, Any]]:
    """服务端代理拉取模型列表 (实时拉取裁定)。api_key 不落日志。"""
    preset = PROVIDER_PRESETS.get(provider)
    if not preset:
        raise ProviderFetchError(f'未知供应商: {provider}')
    base = (base_url_override or preset['base_url']).rstrip('/')
    if not base:
        raise ProviderFetchError(f'{preset["name"]} 需要提供 Base URL')
    if preset['requires_key'] and not api_key:
        raise ProviderFetchError(f'{preset["name"]} 需要 API Key')

    protocol = preset['protocol']
    # urllib 默认 UA 会被 CF 前置的网关（opencode Go 等）以 403/1010 拦掉，
    # 与 llm_client / /test 端点同口径带浏览器 UA。
    headers: dict[str, str] = {
        'User-Agent': 'Mozilla/5.0 L-Port-TextWS/0.1',
        'Content-Type': 'application/json',
    }
    if protocol == 'ollama':
        url = f'{base}/api/tags'
    elif protocol == 'anthropic':
        url = f'{base}/models'
        headers.update({
            'x-api-key': api_key,
            'anthropic-version': '2023-06-01',
        })
    else:
        if not base.endswith('/v1'):
            base = f'{base}/v1'  # 与 /test 端点同启发式
        url = f'{base}/models'
        if preset.get('auth') == 'x-api-key':
            headers['x-api-key'] = api_key  # opencode Go 网关: Bearer 必 401, 只认 x-api-key
        else:
            headers['Authorization'] = f'Bearer {api_key}'

    req = urllib.request.Request(url, headers=headers, method='GET')
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            payload = json.loads(resp.read().decode('utf-8'))
    except urllib.error.HTTPError as e:
        body = e.read().decode('utf-8', errors='replace')[:200]
        raise ProviderFetchError(f'HTTP {e.code}: {body}') from e
    except Exception as e:  # noqa: BLE001 — 网络层异常统一转用户可读信息
        raise ProviderFetchError(f'连接失败: {e}') from e

    return normalize_models_payload(protocol, payload)
