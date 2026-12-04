"""测试 model_context_map — 上下文窗口探测 + 注册表匹配"""

import pytest
from src.services.ai.model_context_map import (
    get_context_window,
    _parse_ctx_from_llama_command,
    _extract_ctx_from_model_list,
    get_effective_context_window,
    DEFAULT_CONTEXT_WINDOW,
)


class TestPrefixMatching:
    """前缀匹配 — 静态注册表"""

    def test_exact_match(self):
        assert get_context_window("deepseek-v4-flash") == 128_000

    def test_versioned_match(self):
        assert get_context_window("gpt-4o-2024-08-06") == 128_000

    def test_qwen3_match(self):
        assert get_context_window("Qwen3-VL-8B-Thinking") == 128_000

    def test_unknown_model_falls_back(self):
        assert get_context_window("some-unknown-model") == DEFAULT_CONTEXT_WINDOW

    def test_empty_model_falls_back(self):
        assert get_context_window("") == DEFAULT_CONTEXT_WINDOW

    def test_null_model_falls_back(self):
        assert get_context_window(None) == DEFAULT_CONTEXT_WINDOW  # type: ignore


class TestParseLlamaCommand:
    """解析 llama_command 中的 -c 参数"""

    def test_simple_c_flag(self):
        assert _parse_ctx_from_llama_command("-c 16384") == 16384

    def test_c_flag_buried_in_args(self):
        cmd = ".\\llama-server.exe -m model.gguf -c 32768 -b 2048 -ngl 99 --host 0.0.0.0"
        assert _parse_ctx_from_llama_command(cmd) == 32768

    def test_multiline_command(self):
        cmd = ".\\llama-server.exe \\\n  -m .\\model.gguf \\\n  -c 16384 -b 2048 \\\n  --host 0.0.0.0"
        assert _parse_ctx_from_llama_command(cmd) == 16384

    def test_no_c_flag_returns_none(self):
        assert _parse_ctx_from_llama_command("--model model.gguf --host 0.0.0.0") is None

    def test_empty_string(self):
        assert _parse_ctx_from_llama_command("") is None

    def test_none_input(self):
        assert _parse_ctx_from_llama_command(None) is None


class TestExtractFromModelList:
    """从 /v1/models 响应中提取上下文窗口"""

    def test_llama_cpp_format(self):
        """llama.cpp: data[0].meta.n_ctx"""
        data = {
            "data": [{
                "id": "model.gguf",
                "object": "model",
                "meta": {"n_ctx": 16384, "n_embd": 4096}
            }]
        }
        assert _extract_ctx_from_model_list(data) == 16384

    def test_llama_cpp_no_meta(self):
        """llama.cpp: 无 meta 字段 → None"""
        data = {"data": [{"id": "model.gguf", "object": "model"}]}
        assert _extract_ctx_from_model_list(data) is None

    def test_openai_format(self):
        """OpenAI: 只有 id/object/owned_by → None"""
        data = {
            "data": [
                {"id": "gpt-4o", "object": "model", "owned_by": "openai"},
                {"id": "gpt-3.5-turbo", "object": "model", "owned_by": "openai"}
            ]
        }
        assert _extract_ctx_from_model_list(data) is None

    def test_empty_data(self):
        assert _extract_ctx_from_model_list({"data": []}) is None

    def test_non_dict_input(self):
        assert _extract_ctx_from_model_list("not a dict") is None  # type: ignore
        assert _extract_ctx_from_model_list(None) is None  # type: ignore

    def test_deepseek_format(self):
        """DeepSeek: data[] 只有 id/object/owned_by → None"""
        data = {
            "data": [
                {"id": "deepseek-v4-flash", "object": "model", "owned_by": "deepseek"},
                {"id": "deepseek-v4-pro", "object": "model", "owned_by": "deepseek"}
            ]
        }
        assert _extract_ctx_from_model_list(data) is None


class TestEffectiveContextWindow:
    """get_effective_context_window 优先级链"""

    def test_budget_cap_overrides_all(self):
        """token_budget_cap > 0 时直接返回，不走探测和前缀匹配"""
        class FakeConfig:
            token_budget_cap = 4096
            provider = "llama"
            base_url = "http://192.168.0.102:8080"
            model_name = "Qwen3-8B"
            llama_command = "-c 16384"

        # cap=4096 优先级最高
        assert get_effective_context_window(FakeConfig()) == 4096

    def test_no_cap_falls_to_prefix(self):
        """无 cap 且非 local provider → 前缀匹配"""
        class FakeConfig:
            token_budget_cap = None
            provider = "deepseek"
            base_url = "https://api.deepseek.com"
            model_name = "deepseek-v4-flash"
            llama_command = ""

        assert get_effective_context_window(FakeConfig()) == 128_000

    def test_no_config_returns_default(self):
        assert get_effective_context_window(None) == DEFAULT_CONTEXT_WINDOW

    def test_local_provider_no_cap_tries_llama_command(self):
        """local provider 无 cap 无 HTTP → 走 llama_command 解析"""
        class FakeConfig:
            token_budget_cap = None
            provider = "llama"
            base_url = ""  # 无 base_url → 跳过 HTTP 探测
            model_name = "model.gguf"
            llama_command = "-c 32768"

        assert get_effective_context_window(FakeConfig()) == 32768

    def test_no_cap_no_command_no_prefix_falls_to_default(self):
        """无 cap / 无 llama_command / 模型名无匹配 → 默认 128K"""
        class FakeConfig:
            token_budget_cap = None
            provider = "custom"
            base_url = ""
            model_name = "totally-unknown-model-xyz"
            llama_command = ""

        assert get_effective_context_window(FakeConfig()) == DEFAULT_CONTEXT_WINDOW
