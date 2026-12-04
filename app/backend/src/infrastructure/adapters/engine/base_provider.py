"""云端引擎 Provider 基类

BaseCloudProvider 现在提供共享 HTTP 能力层：
- _request_json: 统一 HTTP 请求 -> (status_code, parsed_json)，自动 TLS/CDN/JSON 错误分类
- _download_bytes: 统一图片/文件下载
- _poll_until_done: 统一轮询（指数退避）

子类覆写 execute()，调用上述 protected 方法完成 API 交互。
禁止子类直接使用 http.client / urllib.request。
"""

import time
from abc import ABC, abstractmethod
from typing import Any, Callable, Dict, Optional

import httpx

from src.infrastructure.http import CloudEngineError, ErrorCode, check_api_response, create_sync_client, is_ssl_error


class BaseCloudProvider(ABC):
    """云端模型 Provider 基类 —— 含统一 HTTP 能力层。"""

    @abstractmethod
    def execute(self, payload: Dict[str, Any], config: Any,
                timeout: int = 120, get_all: bool = False) -> Any:
        """同步执行一次云端模型调用并返回最终结果。

        Args:
            payload: 任务参数字典（已去除 CloudAdapter 的控制字段）
            config: CloudEngineConfig 配置对象
            timeout: 超时时间（秒）
            get_all: 是否返回全部结果（多图场景）

        Returns:
            bytes 或 List[bytes]：生成的图像字节数据

        Raises:
            CloudEngineError: 所有失败
        """
        raise NotImplementedError

    def ping(self, config: Any) -> Dict[str, Any]:
        """默认实现：所有云端 Provider 都视为 online。"""
        return {
            "status": "online",
            "queue_depth": 0,
            "vram_total_mb": 0,
            "vram_free_mb": 0,
            "gpu_name": "Cloud Provider",
            "temperature": 0,
        }

    # ------------------------------------------------------------------
    # 统一 HTTP 能力层（子类通过 self._xxx() 调用）
    # ------------------------------------------------------------------

    def _request_json(
        self,
        client: httpx.Client,
        method: str,
        url: str,
        *,
        headers: Optional[Dict[str, str]] = None,
        json_body: Optional[Dict[str, Any]] = None,
        data: Optional[bytes] = None,
    ) -> tuple:
        """发送 HTTP 请求并返回 (status_code, parsed_json_dict)。

        网络/SSL/CDN/JSON 解析错误统一转为 CloudEngineError。
        HTTP status code 由调用方自行判断（不同 API 语义不同）。
        """
        provider = type(self).__name__

        try:
            response = client.request(
                method, url, headers=headers or {}, json=json_body, content=data,
            )
        except httpx.TimeoutException as e:
            raise CloudEngineError(
                provider=provider,
                code=ErrorCode.TIMEOUT,
                message=f"Request timed out: {url}",
                raw_detail=str(e),
            ) from e
        except httpx.ConnectError as e:
            if is_ssl_error(e):
                raise CloudEngineError(
                    provider=provider,
                    code=ErrorCode.SSL_ERROR,
                    message=f"SSL handshake failed: {url}",
                    raw_detail=str(e),
                ) from e
            raise CloudEngineError(
                provider=provider,
                code=ErrorCode.NETWORK_ERROR,
                message=f"Connection failed: {url}",
                raw_detail=str(e),
            ) from e
        except httpx.HTTPError as e:
            raise CloudEngineError(
                provider=provider,
                code=ErrorCode.NETWORK_ERROR,
                message=f"HTTP transport error: {url}",
                raw_detail=str(e),
            ) from e

        check_api_response(response, url)

        try:
            return response.status_code, response.json()
        except (ValueError, TypeError) as e:
            raise CloudEngineError(
                provider=provider,
                code=ErrorCode.BAD_RESPONSE,
                message=f"Response was not valid JSON: {response.text[:500]}",
                status_code=response.status_code,
                raw_detail=str(e),
            ) from e

    def _download_bytes(
        self,
        client: httpx.Client,
        url: str,
        *,
        timeout: int = 60,
    ) -> bytes:
        """下载 raw bytes（图片/文件）。

        Raises CloudEngineError(IMAGE_DOWNLOAD_FAILED) on any failure.
        """
        provider = type(self).__name__
        try:
            response = client.get(url, timeout=timeout)
            response.raise_for_status()
            return response.content
        except Exception as e:
            raise CloudEngineError(
                provider=provider,
                code=ErrorCode.IMAGE_DOWNLOAD_FAILED,
                message=f"Failed to download from {url[:120]}: {e}",
                raw_detail=str(e),
            ) from e

    def _poll_until_done(
        self,
        client: httpx.Client,
        request_fn: Callable[[], dict],
        is_done: Callable[[dict], bool],
        *,
        timeout: int = 600,
        initial_interval: float = 2.0,
        backoff_factor: float = 1.2,
        max_interval: float = 5.0,
    ) -> dict:
        """轮询直到 is_done() 返回 True。

        指数退避：initial_interval → 逐次 × backoff_factor → 上限 max_interval。

        Args:
            client: httpx.Client 实例（复用连接）
            request_fn: 零参可调用对象，返回当前状态 dict
            is_done: 接收状态 dict，返回 True 表示完成（内部可抛 CloudEngineError 表示失败）

        Returns:
            最终的状态 dict（满足 is_done() 的那次响应）

        Raises:
            CloudEngineError(POLLING_TIMEOUT): 超时
            CloudEngineError: is_done() 内部抛出的异常原样传播
        """
        provider = type(self).__name__
        start = time.time()
        interval = initial_interval

        while True:
            elapsed = time.time() - start
            if elapsed > timeout:
                raise CloudEngineError(
                    provider=provider,
                    code=ErrorCode.POLLING_TIMEOUT,
                    message=f"Polling timed out after {timeout}s",
                )

            time.sleep(interval)

            result = request_fn()
            if is_done(result):
                return result

            interval = min(interval * backoff_factor, max_interval)
