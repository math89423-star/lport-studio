"""L-Port Steward MCP stdio server.

由 DSH 以 stdio 子进程启动；只做协议翻译，不直接读数据库或文件：
- tools/list → 向 L-Port 内部端点拉取工具目录
- tools/call → 把调用转给内部端点，后端在 steward 会话上下文里执行并做审计

鉴权依赖每轮签发的 `LPORT_STEWARD_MCP_TOKEN`；没有 token 或签名不匹配时
内部端点会拒绝。stdout 只允许 JSON-RPC，日志一律走 stderr。
"""

from __future__ import annotations

import json
import os
import sys
import urllib.error
import urllib.request
from typing import Any


BASE_URL = (os.environ.get('LPORT_STEWARD_MCP_URL') or '').strip().rstrip('/')
TOKEN = (os.environ.get('LPORT_STEWARD_MCP_TOKEN') or '').strip()
SESSION_ID = (os.environ.get('LPORT_STEWARD_MCP_SESSION') or '').strip()
PROTOCOL_VERSION = '2026-07-28'

_CATALOG: list[dict[str, Any]] | None = None


def _log(message: str) -> None:
    print(f'[lport-steward-mcp] {message}', file=sys.stderr, flush=True)


def _request(path: str, payload: dict[str, Any] | None = None, timeout: float = 60.0) -> dict[str, Any]:
    if not BASE_URL or not TOKEN or not SESSION_ID:
        raise RuntimeError('MCP 运行时环境不完整（URL/TOKEN/SESSION）')
    url = f'{BASE_URL}{path}'
    body = None if payload is None else json.dumps(payload, ensure_ascii=False).encode('utf-8')
    req = urllib.request.Request(
        url,
        data=body,
        method='POST' if body is not None else 'GET',
        headers={
            'Content-Type': 'application/json',
            'X-LPort-Steward-Runtime': TOKEN,
            'X-LPort-Steward-Session': SESSION_ID,
        },
    )
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    try:
        with opener.open(req, timeout=timeout) as resp:
            data = json.loads(resp.read().decode('utf-8') or '{}')
    except urllib.error.HTTPError as exc:
        text = exc.read().decode('utf-8', errors='replace')[:500]
        raise RuntimeError(f'内部端点 HTTP {exc.code}: {text}') from exc
    if not isinstance(data, dict):
        raise RuntimeError('内部端点返回非 JSON 对象')
    return data


def _catalog() -> list[dict[str, Any]]:
    global _CATALOG
    if _CATALOG is None:
        data = _request('/catalog', timeout=15.0)
        tools = data.get('tools')
        if not isinstance(tools, list):
            raise RuntimeError('工具目录格式错误')
        _CATALOG = [
            {
                'name': item['name'],
                'description': item.get('description') or item.get('label') or item['name'],
                'inputSchema': item.get('args_schema') or {'type': 'object', 'properties': {}},
            }
            for item in tools
            if isinstance(item, dict) and item.get('name')
        ]
        _log(f'loaded {len(_CATALOG)} tools')
    return _CATALOG


def _handle(msg: dict[str, Any]) -> dict[str, Any] | None:
    method = msg.get('method')
    request_id = msg.get('id')
    if request_id is None:
        # notification（initialized / cancelled 等）不需要响应
        return None

    if method == 'initialize':
        version = (msg.get('params') or {}).get('protocolVersion') or PROTOCOL_VERSION
        return {
            'jsonrpc': '2.0', 'id': request_id,
            'result': {
                'protocolVersion': version,
                'capabilities': {'tools': {'listChanged': False}},
                'serverInfo': {'name': 'lport-steward', 'version': '1.0.0'},
                'instructions': 'L-Port 资源管家工具。写工具的执行方式由 L-Port 当前权限设置决定：审批模式创建审批卡，完全模式直接执行并返回真实结果。',
            },
        }

    if method == 'ping':
        return {'jsonrpc': '2.0', 'id': request_id, 'result': {}}

    if method == 'tools/list':
        try:
            tools = _catalog()
            return {'jsonrpc': '2.0', 'id': request_id, 'result': {'tools': tools}}
        except Exception as exc:
            _log(f'tools/list failed: {exc}')
            return {'jsonrpc': '2.0', 'id': request_id, 'error': {'code': -32603, 'message': str(exc)}}

    if method == 'tools/call':
        params = msg.get('params') or {}
        name = params.get('name')
        arguments = params.get('arguments') or {}
        if not isinstance(name, str) or not name:
            return {'jsonrpc': '2.0', 'id': request_id, 'error': {'code': -32602, 'message': '缺少工具名'}}
        if not isinstance(arguments, dict):
            return {'jsonrpc': '2.0', 'id': request_id, 'error': {'code': -32602, 'message': 'arguments 必须是对象'}}
        try:
            data = _request('/tool', {'name': name, 'arguments': arguments}, timeout=120.0)
            if data.get('ok') is False:
                return {
                    'jsonrpc': '2.0', 'id': request_id,
                    'result': {
                        'content': [{'type': 'text', 'text': str(data.get('error') or '工具执行失败')}],
                        'isError': True,
                        'structuredContent': {'runtime_events': data.get('events') or []},
                    },
                }
            result = data.get('result')
            envelope = {
                'result': result,
                'runtime_events': data.get('events') or [],
            }
            return {
                'jsonrpc': '2.0', 'id': request_id,
                'result': {
                    'content': [{'type': 'text', 'text': json.dumps(envelope, ensure_ascii=False, default=str)}],
                    'structuredContent': envelope,
                },
            }
        except Exception as exc:
            _log(f'tools/call {name} failed: {exc}')
            return {
                'jsonrpc': '2.0', 'id': request_id,
                'result': {
                    'content': [{'type': 'text', 'text': f'工具执行失败: {exc}'}],
                    'isError': True,
                },
            }

    # MCP 客户端在只有 tools 能力时不会请求这些；返回空结果而不是报协议错误。
    if method == 'resources/list':
        return {'jsonrpc': '2.0', 'id': request_id, 'result': {'resources': []}}
    if method == 'resources/templates/list':
        return {'jsonrpc': '2.0', 'id': request_id, 'result': {'resourceTemplates': []}}
    if method == 'prompts/list':
        return {'jsonrpc': '2.0', 'id': request_id, 'result': {'prompts': []}}

    return {'jsonrpc': '2.0', 'id': request_id, 'error': {'code': -32601, 'message': f'未知方法: {method}'}}


def main() -> None:
    _log(f'starting session={SESSION_ID or "-"}')
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            msg = json.loads(line)
        except Exception as exc:
            _log(f'invalid json: {exc}')
            continue
        if isinstance(msg, list):
            responses = [_handle(item) for item in msg if isinstance(item, dict)]
            responses = [item for item in responses if item]
            for response in responses:
                sys.stdout.write(json.dumps(response, ensure_ascii=False) + '\n')
            sys.stdout.flush()
            continue
        if not isinstance(msg, dict):
            continue
        response = _handle(msg)
        if response:
            sys.stdout.write(json.dumps(response, ensure_ascii=False) + '\n')
            sys.stdout.flush()


if __name__ == '__main__':
    main()
