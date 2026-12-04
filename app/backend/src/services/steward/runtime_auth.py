"""Steward DSH 内部工具端点的一次性签名。

MCP server 是 DSH 启动的短命子进程，不能拿数据库/Redis 凭据；它只拿到
本函数签发的、绑定当前 steward 会话与过期时间的 token。后端校验签名后
才允许调用 Steward 工具，避免把 `/agent` 变成任意内部执行入口。
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import time
import uuid
from typing import Any

from src.core.config import Config


def _b64encode(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).rstrip(b'=').decode('ascii')


def _b64decode(text: str) -> bytes:
    padding = '=' * (-len(text) % 4)
    return base64.urlsafe_b64decode(text + padding)


def _secret() -> bytes:
    return (Config.STEWARD_RUNTIME_SECRET or 'lport-steward-runtime-local').encode('utf-8')


def issue(session_id: str, ttl_seconds: int = 3600) -> str:
    payload = {
        'sub': session_id,
        'exp': int(time.time()) + max(60, int(ttl_seconds)),
        'nonce': uuid.uuid4().hex,
    }
    body = _b64encode(json.dumps(payload, separators=(',', ':')).encode('utf-8'))
    sig = _b64encode(hmac.new(_secret(), body.encode('ascii'), hashlib.sha256).digest())
    return f'{body}.{sig}'


def verify(token: str) -> dict[str, Any]:
    try:
        body, signature = (token or '').split('.', 1)
    except ValueError as exc:
        raise ValueError('内部 token 格式错误') from exc
    expected = _b64encode(hmac.new(_secret(), body.encode('ascii'), hashlib.sha256).digest())
    if not hmac.compare_digest(signature, expected):
        raise ValueError('内部 token 签名不匹配')
    try:
        payload = json.loads(_b64decode(body).decode('utf-8'))
    except Exception as exc:
        raise ValueError('内部 token 内容无效') from exc
    if not isinstance(payload, dict) or not payload.get('sub'):
        raise ValueError('内部 token 缺少会话')
    if int(payload.get('exp') or 0) < int(time.time()):
        raise ValueError('内部 token 已过期')
    return payload
