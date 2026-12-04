"""HTTP 基础设施 —— 统一 httpx client、错误分类、SSL/CDN 检测。

所有云端 Provider 和 LLM 客户端应通过本包获取 HTTP 能力，
禁止直接使用 http.client / urllib.request。
"""

from .errors import CloudEngineError, ErrorCode
from .client import create_httpx_client, create_sync_client
from .detection import is_ssl_error, check_api_response, check_llm_response_v2

__all__ = [
    "CloudEngineError",
    "ErrorCode",
    "create_httpx_client",
    "create_sync_client",
    "is_ssl_error",
    "check_api_response",
    "check_llm_response_v2",
]
