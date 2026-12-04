"""DSH 运行时桥接的纯单元测试：事件映射、token、MCP 协议外壳。"""

import json
import time

import pytest

from src.core.config import Config
from src.services.steward.dsh_runtime import DshEventAdapter, StewardDshRuntimeService
from src.services.steward.mcp_server import _handle
from src.services.steward.runtime_auth import issue, verify


class _Callback:
    def __init__(self):
        self.calls = []

    def on_section(self, section):
        self.calls.append(('section', section))

    def on_tool_start(self, tool, args):
        self.calls.append(('tool_start', tool, args))

    def on_tool_end(self, tool, preview=''):
        self.calls.append(('tool_end', tool, preview))

    def on_tool_error(self, tool, error):
        self.calls.append(('tool_error', tool, error))

    def on_artifact(self, kind, title, summary='', payload=None):
        self.calls.append(('artifact', kind, title, summary, payload))

    def on_approval(self, approval):
        self.calls.append(('approval', approval['token']))

    def on_chunk(self, text):
        self.calls.append(('chunk', text))


def test_runtime_token_binds_session_and_rejects_tamper():
    token = issue('steward_test', ttl_seconds=120)
    payload = verify(token)
    assert payload['sub'] == 'steward_test'
    assert payload['exp'] > int(time.time())
    with pytest.raises(ValueError, match='签名'):
        verify(token[:-1] + ('A' if token[-1] != 'A' else 'B'))


def test_runtime_token_rejects_other_secret(monkeypatch):
    monkeypatch.setattr(Config, 'STEWARD_RUNTIME_SECRET', 'test-secret-a')
    token = issue('steward_test', ttl_seconds=120)
    monkeypatch.setattr(Config, 'STEWARD_RUNTIME_SECRET', 'test-secret-b')
    with pytest.raises(ValueError, match='签名'):
        verify(token)


def test_dsh_event_adapter_maps_tool_and_runtime_events():
    callback = _Callback()
    adapter = DshEventAdapter(callback)
    adapter.handle({'type': 'session', 'sessionId': 'session-test'})
    adapter.handle({'type': 'tool_call', 'callId': 'c1', 'tool': 'mcp__lport-steward__env_health', 'input': {}})
    envelope = json.dumps({
        'result': '{"ok": true}',
        'runtime_events': [
            {'type': 'artifact', 'kind': 'environment', 'title': '环境体检', 'summary': 'ok', 'payload': {'checks': []}},
            {'type': 'approval', 'approval': {'token': 'ap1', 'status': 'pending'}},
        ],
    }, ensure_ascii=False)
    adapter.handle({'type': 'tool_result', 'callId': 'c1', 'status': 'completed', 'result': envelope})
    adapter.handle({'type': 'tool_result', 'callId': 'c1', 'status': 'completed', 'result': envelope})
    adapter.handle({'type': 'text', 'text': '资源'})
    adapter.handle({'type': 'text', 'text': '正常'})
    adapter.handle({'type': 'final', 'text': '资源正常'})
    assert adapter.session_id == 'session-test'
    assert adapter.final_text == '资源正常'
    assert ('tool_start', 'env_health', {}) in callback.calls
    assert any(call[0] == 'tool_end' and call[1] == 'env_health' for call in callback.calls)
    assert ('artifact', 'environment', '环境体检', 'ok', {'checks': []}) in callback.calls
    assert [call for call in callback.calls if call[0] == 'approval'] == [('approval', 'ap1')]
    assert ('chunk', '资源') in callback.calls
    assert ('chunk', '正常') in callback.calls


def test_dsh_seed_task_accepts_serialized_history():
    task = StewardDshRuntimeService._build_task(
        '当前问题',
        [{'role': 'user', 'content': '之前的问题'}, {'role': 'assistant', 'content': '之前的回答'}],
        seed=True,
    )
    assert 'user: 之前的问题' in task
    assert 'assistant: 之前的回答' in task
    assert task.endswith('当前问题')


def test_mcp_initialize_and_unknown_method():
    initialized = _handle({'jsonrpc': '2.0', 'id': 1, 'method': 'initialize', 'params': {'protocolVersion': '2026-07-28'}})
    assert initialized['result']['protocolVersion'] == '2026-07-28'
    assert initialized['result']['capabilities']['tools'] == {'listChanged': False}
    unknown = _handle({'jsonrpc': '2.0', 'id': 2, 'method': 'no/such', 'params': {}})
    assert unknown['error']['code'] == -32601
