"""
Flux Provider (Replicate API)

对接 Replicate API 调用 black-forest-labs/flux-kontext-* 等模型。
API 流程：
1. POST /replicate/v1/models/{model}/predictions 创建预测任务
2. 轮询 GET /replicate/v1/predictions/{id} 获取结果
3. 下载结果图片

HTTP 能力通过 BaseCloudProvider._request_json / _poll_until_done / _download_bytes 统一管理。
"""

from typing import Any, Dict

from src.infrastructure.adapters.engine.base_provider import BaseCloudProvider
from src.infrastructure.http import CloudEngineError, ErrorCode
from src.infrastructure.http.client import create_sync_client
from src.utils.logger import global_logger


class FluxProvider(BaseCloudProvider):
    """Replicate Flux 云端 Provider"""

    def ping(self, config: Any) -> Dict[str, Any]:
        return {
            "status": "online",
            "queue_depth": 0,
            "vram_total_mb": 0,
            "vram_free_mb": 0,
            "gpu_name": "Replicate API",
            "temperature": 0,
        }

    def execute(self, payload: Dict[str, Any], config: Any, timeout: int = 300, get_all: bool = False) -> Any:
        """同步执行一次 Flux 请求（Replicate 提交+轮询模型）。

        ``timeout`` 控制读/轮询总超时；写超时固定 60s。
        """
        api_key = config.api_key
        base_url = config.base_url.rstrip('/')
        model = payload.get('model') or config.model_name or 'black-forest-labs/flux-kontext-dev'

        headers = {
            'Authorization': f'Bearer {api_key}',
            'Content-Type': 'application/json',
        }

        with create_sync_client(read_timeout=timeout, write_timeout=60.0) as client:
            # Step 1: 创建预测任务
            input_data = self._build_replicate_input(payload)
            endpoint = f"/replicate/v1/models/{model}/predictions"
            global_logger.info(f"🔮 [FluxProvider] Creating prediction: {base_url}{endpoint}")
            status_code, result = self._request_json(
                client, "POST", f"{base_url}{endpoint}",
                headers=headers, json_body={"input": input_data},
            )

            if status_code not in (200, 201):
                raise CloudEngineError(
                    provider='FluxProvider',
                    code=ErrorCode.PROVIDER_4XX if status_code < 500 else ErrorCode.PROVIDER_5XX,
                    message=f"Create prediction failed (HTTP {status_code})",
                    status_code=status_code,
                )

            prediction_id = result.get('id')
            if not prediction_id:
                raise CloudEngineError(
                    provider='FluxProvider',
                    code=ErrorCode.BAD_RESPONSE,
                    message="Replicate API did not return a prediction ID",
                )

            global_logger.info(f"🔮 [FluxProvider] Prediction created: {prediction_id}")

            # Step 2: 轮询等待完成
            poll_endpoint = f"/replicate/v1/predictions/{prediction_id}"

            def _poll_request() -> dict:
                sc, data = self._request_json(
                    client, "GET", f"{base_url}{poll_endpoint}", headers=headers,
                )
                if sc != 200:
                    raise CloudEngineError(
                        provider='FluxProvider',
                        code=ErrorCode.PROVIDER_5XX if sc >= 500 else ErrorCode.PROVIDER_4XX,
                        message=f"Poll request failed (HTTP {sc})",
                        status_code=sc,
                    )
                return data

            def _is_done(data: dict) -> bool:
                status = data.get('status')
                global_logger.info(f"🔮 [FluxProvider] Task status: {status}")
                if status == 'succeeded':
                    return True
                if status == 'failed':
                    error = data.get('error', 'unknown error')
                    raise CloudEngineError(
                        provider='FluxProvider',
                        code=ErrorCode.PROVIDER_5XX,
                        message=f"Replicate task failed: {error}",
                    )
                if status == 'canceled':
                    raise CloudEngineError(
                        provider='FluxProvider',
                        code=ErrorCode.UNKNOWN,
                        message="Replicate task was canceled",
                    )
                return False

            final_result = self._poll_until_done(
                client, _poll_request, _is_done, timeout=timeout,
            )

            # Step 3: 提取输出 URL
            output = final_result.get('output')
            if isinstance(output, list) and len(output) > 0:
                image_url = output[0]
            elif isinstance(output, str):
                image_url = output
            else:
                raise CloudEngineError(
                    provider='FluxProvider',
                    code=ErrorCode.BAD_RESPONSE,
                    message=f"Unexpected output format from Replicate: {output}",
                )

            # Step 4: 下载结果图片
            global_logger.info(f"🔮 [FluxProvider] Downloading result: {image_url}")
            return self._download_bytes(client, image_url)

    @staticmethod
    def _build_replicate_input(payload: Dict[str, Any]) -> Dict[str, Any]:
        """构建 Replicate API input 字典（纯数据转换，无网络调用）。"""
        input_data: Dict[str, Any] = {}

        if 'prompt' in payload:
            input_data['prompt'] = payload['prompt']

        if 'input_image' in payload:
            input_image = payload['input_image']
            if isinstance(input_image, str):
                if not input_image.startswith('http'):
                    if not input_image.startswith('data:'):
                        input_data['input_image'] = f"data:image/png;base64,{input_image}"
                    else:
                        input_data['input_image'] = input_image
                else:
                    input_data['input_image'] = input_image

        optional_fields = (
            'go_fast', 'guidance', 'aspect_ratio', 'output_format',
            'output_quality', 'num_inference_steps',
        )
        for key in optional_fields:
            if key in payload and payload[key] is not None:
                input_data[key] = payload[key]

        return input_data
