"""LLM 客户端重试口径测试（零网络：用假 httpx 客户端喂异常）

验证：
- 传输层瞬断（RemoteProtocolError / ReadError）→ 重试一次后成功
- 内容审核拒绝（retryable=False）→ 不重试，直接抛出（防烧钱口径不变）
"""

import asyncio
import sys
from pathlib import Path

import httpx
import pytest

_REPO = Path(__file__).resolve().parents[6]
for _p in (_REPO, _REPO / "app" / "plugins", _REPO / "app" / "backend"):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

from app.plugins.functional.common.llm import llm_client as lc  # noqa: E402


def _openai_payload(text: str) -> dict:
    """OpenAI 协议形态的响应体（客户端按 choices 取正文）。"""
    return {
        "choices": [{"message": {"content": text}, "finish_reason": "stop"}],
        "usage": {"prompt_tokens": 10, "completion_tokens": 5},
    }


class _FakeResponse:
    def __init__(self, payload, status=200):
        self._payload = payload
        self.status_code = status
        self.text = str(payload)
        self.content = b"x"
        self.headers = {"content-type": "application/json"}

    def json(self):
        return self._payload


class _FakeClient:
    """按脚本吐异常/响应，统计调用次数。"""

    def __init__(self, script):
        self.script = list(script)
        self.calls = 0

    async def __aenter__(self):
        return self

    async def __aexit__(self, *a):
        return False

    async def post(self, *a, **kw):
        self.calls += 1
        item = self.script.pop(0)
        if isinstance(item, Exception):
            raise item
        return item


@pytest.fixture()
def patch_client(monkeypatch):
    # 重试等待 3s 起 → 测试里把 sleep 换掉，别真等
    async def _no_sleep(_seconds):
        return None

    monkeypatch.setattr(lc.asyncio, "sleep", _no_sleep)

    def _install(script):
        fake = _FakeClient(script)
        monkeypatch.setattr(lc, "create_httpx_client", lambda **kw: fake)
        return fake
    return _install


CFG = {"provider": "opencode", "model": "m", "api_key": "k", "base_url": "https://x/v1"}


def test_transient_disconnect_is_retried(patch_client):
    """服务端中途断开 → 重试一次 → 成功（原来直接失败，漫画链里一格就空）。"""
    ok = _FakeResponse(_openai_payload("收到"))
    fake = patch_client([
        httpx.RemoteProtocolError("Server disconnected without sending a response."),
        ok,
    ])
    client = lc.LLMClient()
    text, _, _ = asyncio.run(client.call_api(
        llm_config=CFG, system_prompt="s", user_prompt="u", json_mode=False,
    ))
    assert fake.calls == 2
    assert "收到" in text


def test_read_error_is_retried(patch_client):
    ok = _FakeResponse(_openai_payload("ok"))
    fake = patch_client([httpx.ReadError("peer closed connection"), ok])
    client = lc.LLMClient()
    text, _, _ = asyncio.run(client.call_api(
        llm_config=CFG, system_prompt="s", user_prompt="u", json_mode=False,
    ))
    assert fake.calls == 2
    assert "ok" in text


def test_persistent_disconnect_raises_after_retries(patch_client):
    fake = patch_client([
        httpx.RemoteProtocolError("Server disconnected without sending a response."),
        httpx.RemoteProtocolError("Server disconnected without sending a response."),
    ])
    client = lc.LLMClient()
    with pytest.raises(Exception):
        asyncio.run(client.call_api(
            llm_config=CFG, system_prompt="s", user_prompt="u", json_mode=False,
        ))
    assert fake.calls == 2


def test_non_retryable_error_not_retried(patch_client):
    """内容审核拒绝（retryable=False）→ 不重试（付费档防烧钱口径不变）。"""
    from src.infrastructure.http.errors import CloudEngineError, ErrorCode

    err = CloudEngineError(
        provider="llm", code=ErrorCode.CONTENT_MODERATION,
        message="审核拒绝", retryable=False,
    )
    fake = patch_client([err])
    client = lc.LLMClient()
    with pytest.raises(Exception):
        asyncio.run(client.call_api(
            llm_config=CFG, system_prompt="s", user_prompt="u", json_mode=False,
        ))
    assert fake.calls == 1


def test_tool_calls_null_does_not_crash(patch_client):
    """provider 回 "tool_calls": null 时不能把整次调用打死（实测随机炸）。

    旧写法 len(raw_msg.get("tool_calls", [])) → 键存在且值为 null 时拿到 None
    → len(None) → TypeError → 整个节点失败。
    """
    payload = {
        "choices": [{"message": {"content": "收到", "tool_calls": None},
                     "finish_reason": "stop"}],
        "usage": {"prompt_tokens": 5, "completion_tokens": 3},
    }
    patch_client([_FakeResponse(payload)])
    client = lc.LLMClient()
    text, _, raw_msg = asyncio.run(client.call_api(
        llm_config=CFG, system_prompt="s", user_prompt="u", json_mode=False,
    ))
    assert "收到" in text
    assert raw_msg.get("tool_calls") is None
