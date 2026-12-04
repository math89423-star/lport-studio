"""Cloud engine payload utilities — shared between CloudAdapter pathway and CloudRunner."""

import base64
from typing import Any, List, Optional


def decode_base64(data: Any) -> Optional[bytes]:
    """Decode a base64 string (with optional data URL prefix) to bytes."""
    if not isinstance(data, str) or not data:
        return None
    raw = data.split(',', 1)[1] if ',' in data else data
    try:
        return base64.b64decode(raw)
    except Exception:
        from src.utils.logger import global_logger
        global_logger.warning('⚠️ [PayloadUtils] base64 解码失败，跳过')
        return None


def decode_base64_list(items: Any) -> List[bytes]:
    """Decode a list of base64 strings, filtering out invalid entries."""
    if not isinstance(items, list):
        return []
    out: List[bytes] = []
    for item in items:
        decoded = decode_base64(item)
        if decoded is not None:
            out.append(decoded)
    return out
