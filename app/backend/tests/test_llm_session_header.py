# backend/tests/test_llm_session_header.py
# opencode 网关会话头: 无 x-opencode-session 网关 400 MissingSessionID。
# 覆盖 copilot 闲聊通道 (LangChain ChatOpenAI) 与 VLM 同步通道的补头逻辑。
# DB 隔离走 conftest.py 统一 tmp 库 (DB-3/DB-4)，零网络调用。
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))  # app/backend → src.*

import pytest

from src.services.ai.llm_service import LLMService, _opencode_session_headers


class TestOpencodeSessionHeaders:
    """helper 本体：opencode 给头，其余不给"""

    def test_opencode_returns_headers(self):
        h = _opencode_session_headers("opencode")
        assert h["x-opencode-session"].startswith("lport-")
        assert "User-Agent" in h

    def test_opencode_case_insensitive(self):
        assert _opencode_session_headers("OpenCode")["x-opencode-session"].startswith("lport-")

    def test_non_opencode_returns_none(self):
        assert _opencode_session_headers("openai") is None
        assert _opencode_session_headers("ollama") is None
        assert _opencode_session_headers(None) is None
        assert _opencode_session_headers("") is None

    def test_session_ids_unique(self):
        assert (
            _opencode_session_headers("opencode")["x-opencode-session"]
            != _opencode_session_headers("opencode")["x-opencode-session"]
        )


def _make_config(client, **overrides):
    payload = {
        "name": "sesshdr-test",
        "provider": "opencode",
        "api_key": "test-key",
        "base_url": "https://opencode.ai/zen/go/v1",
        "model": "muse-spark-test",
    }
    payload.update(overrides)
    resp = client.post("/api/settings/llm/", json=payload)
    assert resp.status_code == 201, resp.get_json()
    return resp.get_json()["data"]


@pytest.mark.usefixtures("app_context")
class TestGetLlmWiresHeader:
    """get_llm 装配的 httpx Client 默认头（零网络，仅构造对象）"""

    def test_opencode_client_carries_session(self, client):
        data = _make_config(client, name="sesshdr-opencode")
        llm = LLMService.get_llm(data["id"])
        sent = dict(llm.root_client._client.headers)
        assert sent.get("x-opencode-session", "").startswith("lport-")

    def test_other_provider_client_has_no_session(self, client):
        data = _make_config(client, name="sesshdr-custom", provider="custom", model="x")
        llm = LLMService.get_llm(data["id"])
        sent = dict(llm.root_client._client.headers)
        assert "x-opencode-session" not in sent
