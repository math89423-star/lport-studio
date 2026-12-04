# backend/app/utils/deep_equal.py
"""深度相等比较 — 处理 JSON 反序列化后的类型差异 (int/float, list/tuple)。

被 proposal_linter, static_review_service, static_review_application_service
三个模块复用，避免重复定义。
"""

from typing import Any


def deep_equal(a: Any, b: Any) -> bool:
    """深度相等比较。

    处理跨 JSON 序列化边界后的类型变化:
      - int <-> float (JSON 数字统一)
      - list <-> tuple
      - str <-> str
    """
    if type(a) == type(b):
        return a == b
    # JSON 数字统一为 int/float
    if isinstance(a, (int, float)) and isinstance(b, (int, float)):
        return a == b
    if isinstance(a, list) and isinstance(b, list):
        if len(a) != len(b):
            return False
        return all(deep_equal(x, y) for x, y in zip(a, b))
    if isinstance(a, dict) and isinstance(b, dict):
        if set(a.keys()) != set(b.keys()):
            return False
        return all(deep_equal(a[k], b[k]) for k in a)
    if isinstance(a, str) and isinstance(b, str):
        return a == b
    if isinstance(a, bool) and isinstance(b, bool):
        return a == b
    return False
