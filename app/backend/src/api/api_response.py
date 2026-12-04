# backend/app/api/response.py
# 统一 API 响应格式 — 消除 message/success 双标

from flask import jsonify
from typing import Any, Optional


def ok(data: Any = None, msg: Optional[str] = None, **extra) -> tuple:
    """成功响应: {"message": "success", "data": ..., ...}

    Args:
        data: 响应数据体
        msg: 可选的成功提示消息（放在 detail 字段，不会覆盖 message 指示器）
        **extra: 额外的顶层字段（如 total）
    """
    body = {"message": "success"}
    if data is not None:
        body["data"] = data
    if msg is not None:
        body["detail"] = msg
    body.update(extra)
    return jsonify(body), 200


def created(data: Any = None) -> tuple:
    """201 创建成功"""
    body = {"message": "success"}
    if data is not None:
        body["data"] = data
    return jsonify(body), 201


def fail(error: str, status: int = 500) -> tuple:
    """失败响应: {"message": "error", "error": "..."}"""
    return jsonify({"message": "error", "error": error}), status


def not_found(entity: str = "Resource") -> tuple:
    """404"""
    return fail(f"{entity} not found", 404)


def bad_request(error: str) -> tuple:
    """400"""
    return fail(error, 400)
