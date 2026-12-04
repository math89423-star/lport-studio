# backend/app/api/execution/auth.py
"""Atelier execution API 的入站闸门。

不改变前端与既有管理 API 的访问方式；只保护 /api/execution/* 这一条
机器对机器的执行面。密钥只从环境变量读取，未配置时保持本地开发可用。
"""
from __future__ import annotations

import hmac

from flask import current_app, g, request

from src.api.api_response import fail

_API_KEY_HEADER = 'X-LPort-Execution-Key'
_AUTHORIZATION_HEADER = 'Authorization'
_BEARER_PREFIX = 'Bearer '


def authorize_execution_request() -> tuple | None:
    if request.method == 'OPTIONS':
        return None

    expected = str(current_app.config.get('EXECUTION_API_KEY') or '').strip()
    if not expected:
        g.execution_project_id = None
        return None

    provided = str(request.headers.get(_API_KEY_HEADER) or '').strip()
    if not provided:
        authorization = str(request.headers.get(_AUTHORIZATION_HEADER) or '').strip()
        if authorization.startswith(_BEARER_PREFIX):
            provided = authorization[len(_BEARER_PREFIX):].strip()

    if not provided or not hmac.compare_digest(provided, expected):
        return fail('unauthorized', 401)

    g.execution_project_id = str(
        current_app.config.get('EXECUTION_PROJECT_ID') or 'default'
    ).strip()
    return None
