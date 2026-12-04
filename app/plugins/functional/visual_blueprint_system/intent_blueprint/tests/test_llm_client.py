"""测试 LLMClient — response_format 条件注入 + Authorization 头条件发送"""

import json
from unittest.mock import AsyncMock, patch, MagicMock

import pytest


@pytest.fixture
def captured_request():
    """捕获最后一次 POST 请求的 kwargs（url, headers, json payload）。"""
    return {}


@pytest.fixture
def mock_httpx(captured_request):
    """Mock create_httpx_client + httpx.AsyncClient，捕获请求参数并返回有效响应。"""

    class FakeResponse:
        status_code = 200
        headers = {"content-type": "application/json"}
        text = '{"choices":[{"message":{"content":"{\\"result\\": \\"ok\\"}"}}]}'

        @staticmethod
        def json():
            return {
                "choices": [{"message": {"content": '{"result": "ok"}'}}],
            }

    async def fake_post(url, **kwargs):
        captured_request["url"] = url
        captured_request["headers"] = kwargs.get("headers", {})
        captured_request["json"] = kwargs.get("json", {})
        return FakeResponse()

    mock_client = AsyncMock()
    mock_client.post = fake_post
    mock_client.__aenter__ = AsyncMock(return_value=mock_client)
    mock_client.__aexit__ = AsyncMock(return_value=None)

    with patch(
        "app.plugins.functional.common.llm.llm_client.create_httpx_client",
        return_value=mock_client,
    ):
        yield mock_client


class TestResponseFormat:
    """response_format 仅在 supports_response_format=True 时注入"""

    @pytest.mark.asyncio
    async def test_ollama_skips_response_format(self, mock_httpx, captured_request):
        from app.plugins.functional.common.llm.llm_client import LLMClient

        client = LLMClient()
        config = {
            "api_key": "",
            "base_url": "http://192.168.1.50:11434",
            "model": "llama3.2-vision",
            "provider": "ollama",
            "supports_response_format": False,
        }
        await client.call_api(config, "system", "user")
        assert "response_format" not in captured_request["json"]

    @pytest.mark.asyncio
    async def test_openai_includes_response_format(self, mock_httpx, captured_request):
        from app.plugins.functional.common.llm.llm_client import LLMClient

        client = LLMClient()
        config = {
            "api_key": "sk-test",
            "base_url": "https://api.openai.com",
            "model": "gpt-4o",
            "provider": "openai",
            "supports_response_format": True,
        }
        await client.call_api(config, "system", "user")
        assert "response_format" in captured_request["json"]
        assert captured_request["json"]["response_format"] == {"type": "json_object"}

    @pytest.mark.asyncio
    async def test_default_true_when_key_missing(self, mock_httpx, captured_request):
        """supports_response_format 缺省时默认为 True（向后兼容）"""
        from app.plugins.functional.common.llm.llm_client import LLMClient

        client = LLMClient()
        config = {
            "api_key": "sk-test",
            "base_url": "https://api.openai.com",
            "model": "gpt-4o",
        }
        await client.call_api(config, "system", "user")
        assert "response_format" in captured_request["json"]


class TestAuthorizationHeader:
    """api_key 为空时跳过 Authorization 头，非空时正常发送"""

    @pytest.mark.asyncio
    async def test_empty_api_key_skips_auth_header(self, mock_httpx, captured_request):
        from app.plugins.functional.common.llm.llm_client import LLMClient

        client = LLMClient()
        config = {
            "api_key": "",
            "base_url": "http://192.168.1.50:11434",
            "model": "llama3.2-vision",
            "provider": "ollama",
            "supports_response_format": False,
        }
        await client.call_api(config, "system", "user")
        assert "Authorization" not in captured_request["headers"]

    @pytest.mark.asyncio
    async def test_non_empty_api_key_sends_bearer_token(self, mock_httpx, captured_request):
        from app.plugins.functional.common.llm.llm_client import LLMClient

        client = LLMClient()
        config = {
            "api_key": "sk-test-key",
            "base_url": "https://api.openai.com",
            "model": "gpt-4o",
            "provider": "openai",
            "supports_response_format": True,
        }
        await client.call_api(config, "system", "user")
        assert captured_request["headers"]["Authorization"] == "Bearer sk-test-key"

    @pytest.mark.asyncio
    async def test_content_type_always_present(self, mock_httpx, captured_request):
        from app.plugins.functional.common.llm.llm_client import LLMClient

        client = LLMClient()
        config = {
            "api_key": "",
            "base_url": "http://localhost:11434",
            "model": "qwen:7b",
            "provider": "ollama",
            "supports_response_format": False,
        }
        await client.call_api(config, "system", "user")
        assert captured_request["headers"]["Content-Type"] == "application/json"
