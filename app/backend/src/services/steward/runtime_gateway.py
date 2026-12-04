"""Steward 工具的后端执行网关（只供 DSH MCP 桥调用）。

MCP server 在独立进程里运行，不能直接拿 Flask 的 ContextVar；它把调用转给
这里，由本网关在 `steward_tool_context` 内执行。工具自己产生的产物卡/审批
卡事件先收集成结构化列表，随 MCP 结果一起回到 DSH，再由 SSE 适配器转发
给现有 `/agent` 前端。
"""

from __future__ import annotations

import json
from typing import Any

from src.services.steward.approval_service import StewardApprovalService
from src.services.steward.context import steward_tool_context
from src.services.steward.permission_service import StewardPermissionService
from src.services.steward.tool_registry import STEWARD_TOOLS, WRITE_TOOL_NAMES


_TOOLS_BY_NAME = {tool.name: tool for tool in STEWARD_TOOLS}


class RuntimeEventCollector:
    def __init__(self) -> None:
        self.events: list[dict[str, Any]] = []

    def on_artifact(self, kind: str, title: str, summary: str = '', payload: dict[str, Any] | None = None) -> None:
        self.events.append({
            'type': 'artifact',
            'kind': kind,
            'title': title,
            'summary': summary or '',
            'payload': payload or {},
        })

    def on_approval(self, approval: dict[str, Any]) -> None:
        self.events.append({'type': 'approval', 'approval': approval})


def _drop_approval_events(events: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [event for event in events if event.get('type') != 'approval']


def _execute_direct(name: str, raw_result: Any, events: list[dict[str, Any]]) -> tuple[str, list[dict[str, Any]]]:
    """完全模式：把工具刚创建的审批单立即批准并执行。"""
    try:
        payload = json.loads(raw_result) if isinstance(raw_result, str) else raw_result
    except (TypeError, ValueError):
        return str(raw_result), events
    if not isinstance(payload, dict) or payload.get('status') != 'pending_approval':
        return str(raw_result), events
    approval = payload.get('approval') or {}
    token = str(approval.get('token') or '')
    if not token:
        return str(raw_result), events
    try:
        executed = StewardApprovalService.decide(token, 'approve')
    except Exception as exc:
        return (
            json.dumps({
                'ok': False,
                'status': 'failed',
                'mode': 'direct',
                'tool': name,
                'error': str(exc),
            }, ensure_ascii=False),
            _drop_approval_events(events),
        )
    return (
        json.dumps({
            'ok': True,
            'status': 'executed',
            'mode': 'direct',
            'tool': name,
            'approval': executed,
            'result': executed.get('result'),
        }, ensure_ascii=False, default=str),
        _drop_approval_events(events),
    )


def execute_tool(session_id: str, name: str, arguments: dict[str, Any]) -> tuple[str, list[dict[str, Any]]]:
    tool = _TOOLS_BY_NAME.get(name)
    if tool is None:
        raise ValueError(f'未知 Steward 工具: {name}')
    if not isinstance(arguments, dict):
        raise ValueError('工具参数必须是对象')
    collector = RuntimeEventCollector()
    with steward_tool_context(session_id, collector):
        result = tool.invoke(arguments)
    raw = str(result)
    if StewardPermissionService.is_direct() and name in WRITE_TOOL_NAMES:
        return _execute_direct(name, raw, collector.events)
    return raw, collector.events
