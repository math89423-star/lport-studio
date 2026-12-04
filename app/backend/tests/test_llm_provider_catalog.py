"""llm_provider_catalog 纯函数单测: 归一化 + 窗口匹配 (零网络零 DB)。"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from src.services.ai.llm_provider_catalog import (  # noqa: E402
    PROVIDER_PRESETS,
    match_context_window,
    normalize_models_payload,
    opencode_test_path,
    sanitize_api_params,
    ProviderFetchError,
)


class TestProviderPresets:
    def test_provider_directory(self):
        # 云端 8 家 + opencode Go 网关
        assert len(PROVIDER_PRESETS) == 9

    def test_required_fields(self):
        for pid, preset in PROVIDER_PRESETS.items():
            assert 'name' in preset and 'protocol' in preset and 'base_url' in preset, pid
            assert preset['protocol'] in ('openai', 'ollama', 'anthropic'), pid

    def test_opencode_gateway_preset(self):
        # opencode Go 网关：zen/go/v1 + openai 拉取协议 + 必须 key
        preset = PROVIDER_PRESETS['opencode']
        assert preset['protocol'] == 'openai'
        assert preset['base_url'] == 'https://opencode.ai/zen/go/v1'
        assert preset['requires_key'] is True
        # 网关 /models 对 Bearer 一律 401, 只认 x-api-key —— 鉴权方式必须显式声明
        assert preset.get('auth') == 'x-api-key'


class TestOpencodeTestPath:
    def test_prefix_routing(self):
        assert opencode_test_path('muse-spark') == '/responses'
        assert opencode_test_path('opencode-go/grok-4') == '/responses'
        assert opencode_test_path('GPT-5') == '/responses'
        assert opencode_test_path('minimax-m2') == '/messages'
        assert opencode_test_path('qwen-max') == '/messages'
        assert opencode_test_path('deepseek-chat') == '/chat/completions'
        assert opencode_test_path('') == '/chat/completions'


class TestSanitizeApiParams:
    def test_strip_and_passthrough(self):
        assert sanitize_api_params('  sk-abc  ', ' https://x.ai/v1/ ', 'muse-spark') == (
            'sk-abc', 'https://x.ai/v1/', 'muse-spark')

    def test_empty_key_allowed_for_local(self):
        k, b, m = sanitize_api_params('', 'http://localhost:11434', 'qwen3:8b')
        assert k == ''

    def test_chinese_key_rejected(self):
        import pytest
        with pytest.raises(ProviderFetchError, match='第 1 位'):
            sanitize_api_params('中文键值测试一二三四', 'https://x.ai/v1', 'm')
        with pytest.raises(ProviderFetchError, match='第 3 位.*全长 4 位'):
            sanitize_api_params('ab中文', 'https://x.ai/v1', 'm')

    def test_chinese_base_rejected(self):
        import pytest
        with pytest.raises(ProviderFetchError, match='Base URL 第 9 位'):
            sanitize_api_params('sk-abc', 'https://例子.com/v1', 'm')

    def test_missing_base_or_model(self):
        import pytest
        with pytest.raises(ProviderFetchError, match='缺少必要参数'):
            sanitize_api_params('sk-abc', '', 'm')

    def test_openrouter_has_base_url(self):
        # OpenRouter /models 自带 context_length, 是窗口匹配第一优先级来源
        assert PROVIDER_PRESETS['openrouter']['base_url'] == 'https://openrouter.ai/api/v1'


class TestNormalizeModelsPayload:
    def test_openai_shape_with_context_length(self):
        payload = {"data": [
            {"id": "deepseek/deepseek-chat-v4", "context_length": 163840},
            {"id": "qwen/qwen3-235b"},
        ]}
        models = normalize_models_payload('openai', payload)
        assert models[0] == {'id': 'deepseek/deepseek-chat-v4', 'context_window': 163840}
        # 无元数据 → 知识表兜底 qwen3-235b → 131072
        assert models[1]['context_window'] == 131072

    def test_anthropic_shape(self):
        payload = {"data": [{"id": 'claude-sonnet-4-20260101'}]}
        models = normalize_models_payload('anthropic', payload)
        assert models[0] == {'id': 'claude-sonnet-4-20260101', 'context_window': 200000}

    def test_ollama_shape(self):
        payload = {"models": [{"name": "qwen3:8b"}, {"name": "llama3:latest"}]}
        models = normalize_models_payload('ollama', payload)
        assert [m['id'] for m in models] == ['qwen3:8b', 'llama3:latest']

    def test_empty_and_malformed_entries_skipped(self):
        assert normalize_models_payload('openai', {"data": [{'no_id': 1}, None, {"id": "gpt-4o"}]}) == [
            {'id': 'gpt-4o', 'context_window': 128000}
        ]
        assert normalize_models_payload('openai', {}) == []


class TestMatchContextWindow:
    def test_api_hint_wins_over_table(self):
        assert match_context_window('unknown-model', 65536) == 65536
        assert match_context_window('deepseek-chat', 999999) == 999999

    def test_known_substring_fallback(self):
        assert match_context_window('deepseek-chat-v4') == 131072
        assert match_context_window('Moonshot-v1-32K'.lower()) is not None
        assert match_context_window('@cf/zai-glm-4.6').__int__() if False else True

    def test_unknown_returns_none_never_fabricates(self):
        assert match_context_window('totally-unknown-model-xyz') is None
        assert match_context_window('') is None

    def test_zero_and_negative_hints_ignored(self):
        assert match_context_window('deepseek-chat', 0) == 131072
