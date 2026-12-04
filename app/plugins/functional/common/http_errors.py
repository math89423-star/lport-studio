"""CloudEngineError 统一异常体系 —— 插件侧独立副本。

所有云端 Provider 的外部失败必须抛 CloudEngineError，禁止抛裸 Exception / ValueError。
后端规范源: src/infrastructure/http/errors.py（改动本文件前先核对是否漂移）。
匿名兜底场景: 捕获处通过 `CloudEngineError is not None` 探测本模块是否可用。
"""

from enum import Enum
from typing import Any, Optional


class ErrorCode(str, Enum):
    """云端错误码 —— str Enum，自然可 JSON 序列化。"""

    AUTH_ERROR = "AUTH_ERROR"                 # 401, 403
    RATE_LIMITED = "RATE_LIMITED"              # 429
    TIMEOUT = "TIMEOUT"                       # connect / read timeout
    SSL_ERROR = "SSL_ERROR"                   # TLS handshake failure
    NETWORK_ERROR = "NETWORK_ERROR"           # DNS / connection refused / HTTP transport
    CDN_HTML_RESPONSE = "CDN_HTML_RESPONSE"    # CDN/gateway returned HTML instead of JSON
    BAD_RESPONSE = "BAD_RESPONSE"             # JSON parse failure / missing required fields
    CONTENT_MODERATION = "CONTENT_MODERATION"  # safety / content policy block (non-retryable, adjust prompt)
    PROVIDER_4XX = "PROVIDER_4XX"             # other 4xx (non-401/403/429)
    PROVIDER_5XX = "PROVIDER_5XX"             # 5xx server errors
    IMAGE_DOWNLOAD_FAILED = "IMAGE_DOWNLOAD_FAILED"
    POLLING_TIMEOUT = "POLLING_TIMEOUT"
    UNKNOWN = "UNKNOWN"


RETRYABLE_CODES = frozenset({
    ErrorCode.NETWORK_ERROR,
    ErrorCode.TIMEOUT,
    ErrorCode.RATE_LIMITED,
    ErrorCode.SSL_ERROR,
    ErrorCode.PROVIDER_5XX,
    ErrorCode.IMAGE_DOWNLOAD_FAILED,
})


class CloudEngineError(Exception):
    """云端 Provider 统一结构化异常。

    TaskExecutor 状态机通过 retryable 判断是否触发 failover。
    """

    def __init__(
        self,
        provider: str,
        code: ErrorCode,
        message: str,
        *,
        retryable: Optional[bool] = None,
        status_code: Optional[int] = None,
        raw_detail: Any = None,
    ):
        self.provider = provider
        self.code = code
        self.retryable = retryable if retryable is not None else (code in RETRYABLE_CODES)
        self.status_code = status_code
        self.raw_detail = raw_detail
        super().__init__(f"[{provider}] [{code.value}] {message}")

    def __repr__(self) -> str:
        return (
            f"CloudEngineError(provider={self.provider!r}, code={self.code.value}, "
            f"retryable={self.retryable}, status_code={self.status_code})"
        )

    def to_dict(self) -> dict:
        return {
            "provider": self.provider,
            "code": self.code.value,
            "message": str(self),
            "retryable": self.retryable,
            "status_code": self.status_code,
        }
