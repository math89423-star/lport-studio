"""
GPT-Image Provider

对接 OpenAI / VectorEngine gpt-image-2 等 GPT 系列图像 API。
支持两种模式：
- generations: 文生图 (POST /v1/images/generations, JSON body)
- edits: 图生图/编辑 (POST /v1/images/edits, multipart/form-data)

HTTP 能力通过 BaseCloudProvider._request_json / _download_bytes 统一管理。
"""

import base64
import json
import time
import uuid
from typing import Any, Dict, List, Optional

import httpx

from src.infrastructure.adapters.engine.base_provider import BaseCloudProvider
from src.infrastructure.http import CloudEngineError, ErrorCode
from src.infrastructure.http.client import create_sync_client
from src.utils.logger import global_logger


def _extract_violations(msg: str) -> str:
    """从 API 错误消息中提取违规类别字符串。

    支持 3 种已知格式：
    - safety_violations=sexual,violence.  → "sexual, violence"
    - safety_violations=['sexual']       → "sexual"
    - Content filtered: sexual           → "sexual"
    """
    import re

    # 格式 1: safety_violations=xxx 后跟句号或空白
    m = re.search(r'safety_violations[=\s:]+(.+?)(?:\.\s|\s*$)', msg)
    if m:
        raw = m.group(1).strip()
        # 可能是 Python 风格的列表字符串 ["sexual", "violence"]
        if raw.startswith('['):
            try:
                import json
                parsed = json.loads(raw.replace("'", '"'))
                if isinstance(parsed, list):
                    return ', '.join(str(v) for v in parsed)
            except (json.JSONDecodeError, ValueError):
                pass
        return raw.strip("[]'\" ")

    # 格式 2: 消息开头或 "violations:" 后的内容
    m = re.search(r'violations?\s*[:=]\s*(.+?)(?:\.\s|\s*$)', msg.lower())
    if m:
        return m.group(1).strip()

    return 'unknown'


class GptImageProvider(BaseCloudProvider):
    """GPT-Image 云端 Provider"""

    def ping(self, config: Any) -> Dict[str, Any]:
        return {
            "status": "online",
            "queue_depth": 0,
            "vram_total_mb": 0,
            "vram_free_mb": 0,
            "gpu_name": "GPT-Image API",
            "temperature": 0,
        }

    def execute(self, payload: Dict[str, Any], config: Any, timeout: int = 120, get_all: bool = False) -> Any:
        """同步执行一次 GPT-Image 请求并返回图像字节。

        payload 包含用户原始字段 + 可选工程字段：
        - _images: list[bytes] —— 参考图/原图，存在则走 edits
        - _mask: bytes —— 蒙版，可选

        VectorEngine API 使用 'format' 参数而非 'output_format'，
        此方法会自动将 output_format 映射为 format。

        ``timeout`` 仅控制读超时（服务端处理时间）；写超时固定 60s。
        """
        images_bytes_list = payload.pop('_images', None) or []
        mask_bytes = payload.pop('_mask', None)
        mode = 'edits' if images_bytes_list else 'generations'

        api_key = config.api_key
        base_url = config.base_url.rstrip('/')
        model = payload.get('model') or config.model_name

        headers_base = {
            'Accept': 'application/json',
            'Authorization': f'Bearer {api_key}',
        }

        _t0 = time.time()
        with create_sync_client(read_timeout=timeout, write_timeout=60.0) as client:
            if mode == 'edits' and images_bytes_list:
                endpoint = "/v1/images/edits"
                body, content_type = self._build_multipart_edit(
                    model=model,
                    prompt=payload.get('prompt', ''),
                    images=images_bytes_list,
                    mask_bytes=mask_bytes,
                    size=payload.get('size', '1024x1024'),
                    quality=payload.get('quality', 'medium'),
                    n=payload.get('n', 1),
                    background=payload.get('background'),
                    moderation=payload.get('moderation'),
                )
                _body_mb = len(body) / (1024 * 1024)
                global_logger.info(
                    "[GptImageProvider] edits 请求开始 | model=%s size=%s quality=%s images=%d body=%.1fMB timeout=%ds",
                    model, payload.get('size'), payload.get('quality'), len(images_bytes_list), _body_mb, timeout,
                )
                headers_base['Content-Type'] = content_type
                status_code, result = self._request_json(
                    client, "POST", f"{base_url}{endpoint}",
                    headers=headers_base, data=body,
                )
                _elapsed = time.time() - _t0
                global_logger.info("[GptImageProvider] edits 请求完成 | elapsed=%.1fs", _elapsed)
            else:
                endpoint = "/v1/images/generations"
                request_body = {"model": model, "prompt": payload.get('prompt', '')}
                for key in ('n', 'size', 'quality', 'background', 'moderation',
                            'output_compression'):
                    val = payload.get(key)
                    if val is not None:
                        request_body[key] = val

                # output_format -> format 映射（VectorEngine API 使用 'format'）
                output_format = payload.get('output_format')
                if output_format:
                    request_body['format'] = output_format

                if not request_body.get('n'):
                    request_body['n'] = 1
                if not request_body.get('size'):
                    request_body['size'] = '1024x1024'
                if not request_body.get('quality'):
                    request_body['quality'] = 'medium'
                if not request_body.get('format'):
                    request_body['format'] = 'png'

                headers_base['Content-Type'] = 'application/json'
                global_logger.info("[GptImageProvider] generations 请求开始 | model=%s size=%s timeout=%ds", model, request_body.get('size'), timeout)
                status_code, result = self._request_json(
                    client, "POST", f"{base_url}{endpoint}",
                    headers=headers_base, json_body=request_body,
                )
                _elapsed = time.time() - _t0
                global_logger.info("[GptImageProvider] generations 请求完成 | elapsed=%.1fs", _elapsed)

            if status_code != 200:
                self._handle_api_error(status_code, result)

            images_data = result.get('data', [])
            if not images_data:
                raise CloudEngineError(
                    provider='GptImageProvider',
                    code=ErrorCode.BAD_RESPONSE,
                    message="Cloud API returned empty data — no images generated.",
                    status_code=status_code,
                )

            all_bytes: List[bytes] = []
            for item in images_data:
                img_bytes = self._download_image_data(client, item)
                all_bytes.append(img_bytes)
                if not get_all:
                    return img_bytes

            if get_all:
                return all_bytes

            raise CloudEngineError(
                provider='GptImageProvider',
                code=ErrorCode.BAD_RESPONSE,
                message="Cloud API returned no usable image data.",
                status_code=status_code,
            )

    def _handle_api_error(self, status_code: int, result: dict) -> None:
        """将 API error 响应翻译为 CloudEngineError。

        VectorEngine / OpenAI 兼容 API 的 error 对象字段不统一：
        - OpenAI 用 error.code（moderation 时为 "content_filter" 或 "moderation_blocked"）
        - VectorEngine 用 error.type
        同时兜底检测 message 中的 safety_violations / content_filter 关键词。

        已知 moderation 触发路径（均会进入此方法）：
        - code == "content_filter" / "moderation_blocked"
        - msg 含 "safety_violations"
        - status 400 且 msg 含 "safety" / "content filter" / "rejected"
        """
        error = result.get('error', {}) if isinstance(result, dict) else {}
        code = (error.get('code') or error.get('type')) if isinstance(error, dict) else None
        msg = error.get('message', '') if isinstance(error, dict) else str(result)

        # 多路 moderation 检测
        is_moderation = (
            code in ('moderation_blocked', 'content_filter', 'moderation')
            or 'safety_violations' in (msg or '')
            or ('safety' in (msg or '').lower() and 'rejected' in (msg or '').lower())
        )
        if is_moderation:
            violations = _extract_violations(msg or '')
            global_logger.warning(
                "🛡️ [GptImageProvider] 安全审核拦截 (HTTP %d, code=%s): %s",
                status_code, code, msg[:300],
            )
            raise CloudEngineError(
                provider='GptImageProvider',
                code=ErrorCode.CONTENT_MODERATION,
                message=(
                    f"Content blocked by cloud safety policy"
                    f" (violations: {violations}). "
                    f"Adjust prompt or reference image and retry."
                ),
                status_code=status_code,
            )

        if status_code in (401, 403):
            raise CloudEngineError(
                provider='GptImageProvider',
                code=ErrorCode.AUTH_ERROR,
                message=f"Authentication failed (HTTP {status_code}): {msg[:300]}",
                status_code=status_code,
            )
        if status_code == 429:
            raise CloudEngineError(
                provider='GptImageProvider',
                code=ErrorCode.RATE_LIMITED,
                message=f"Rate limited (HTTP 429): {msg[:300]}",
                status_code=status_code,
            )
        if 400 <= status_code < 500:
            global_logger.warning(
                "⚠️ [GptImageProvider] 非预期 4xx (HTTP %d, code=%s): %s",
                status_code, code, msg[:300],
            )
            raise CloudEngineError(
                provider='GptImageProvider',
                code=ErrorCode.PROVIDER_4XX,
                message=f"API error (HTTP {status_code}): {msg[:300]}",
                status_code=status_code,
            )
        raise CloudEngineError(
            provider='GptImageProvider',
            code=ErrorCode.PROVIDER_5XX,
            message=f"Server error (HTTP {status_code}): {msg[:300]}",
            status_code=status_code,
        )

    def _download_image_data(self, client: httpx.Client, item: dict) -> bytes:
        """从 API 响应 item 中下载图片数据（b64_json 或 url）。"""
        if 'b64_json' in item:
            return base64.b64decode(item['b64_json'])
        if 'url' in item:
            return self._download_bytes(client, item['url'])
        raise CloudEngineError(
            provider='GptImageProvider',
            code=ErrorCode.BAD_RESPONSE,
            message="Response image item has neither 'url' nor 'b64_json'.",
        )

    @staticmethod
    def _build_multipart_edit(
        model: str,
        prompt: str,
        images: list,
        mask_bytes: Optional[bytes],
        size: str,
        quality: str,
        n: int,
        background: Optional[str],
        moderation: Optional[str],
    ) -> tuple:
        """构建 multipart/form-data 请求体（纯数据转换，无网络调用）。"""
        boundary = uuid.uuid4().hex
        lines = []

        def add_field(name, value):
            lines.append(f'--{boundary}\r\n'.encode())
            lines.append(f'Content-Disposition: form-data; name="{name}"\r\n\r\n'.encode())
            lines.append(f'{value}\r\n'.encode())

        def add_file(name, filename, data, content_type='application/octet-stream'):
            lines.append(f'--{boundary}\r\n'.encode())
            lines.append(
                f'Content-Disposition: form-data; name="{name}"; filename="{filename}"\r\n'.encode()
            )
            lines.append(f'Content-Type: {content_type}\r\n\r\n'.encode())
            lines.append(data)
            lines.append(b'\r\n')

        for i, img_bytes in enumerate(images):
            add_file('image', f'image_{i}.png', img_bytes, 'image/png')

        add_field('prompt', prompt)
        add_field('model', model)
        add_field('n', str(n))
        if size:
            add_field('size', size)
        if quality:
            add_field('quality', quality)
        if background:
            add_field('background', background)
        if moderation:
            add_field('moderation', moderation)
        if mask_bytes:
            add_file('mask', 'mask.png', mask_bytes, 'image/png')

        lines.append(f'--{boundary}--\r\n'.encode())
        body = b''.join(lines)
        content_type = f'multipart/form-data; boundary={boundary}'
        return body, content_type
