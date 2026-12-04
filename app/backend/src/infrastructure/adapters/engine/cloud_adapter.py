"""
云端引擎统一适配器

CloudAdapter 作为云端引擎的统一入口，根据 provider 分发到具体的 Provider 实现
"""
import uuid
import threading
from typing import Dict, Any, Optional

from src.infrastructure.adapters.engine.base_adapter import BaseEngineAdapter
from src.infrastructure.adapters.engine.base_provider import BaseCloudProvider
from src.utils.logger import global_logger


class CloudAdapter(BaseEngineAdapter):
    """
    云端引擎统一适配器

    根据配置中的 provider 字段，分发到具体的云端模型 Provider：
    - gpt_image: GptImageProvider（已实现）
    - flux: FluxProvider（已实现）
    - novelai: NovelAIProvider（已实现）
    - tsubaki: TsubakiProvider（占位，spec_pending，零开销拦截）
    - gemini: 暂未实装，调用会返回明确错误提示
    """

    def __init__(self):
        self._pending = {}
        self._lock = threading.Lock()
        self._providers: Dict[str, BaseCloudProvider] = {}
        self._init_providers()

    def _init_providers(self):
        """初始化所有 Provider"""
        from src.infrastructure.adapters.engine.providers.gpt_image_provider import GptImageProvider
        from src.infrastructure.adapters.engine.providers.flux_provider import FluxProvider
        from src.infrastructure.adapters.engine.providers.novelai_provider import NovelAIProvider
        from src.infrastructure.adapters.engine.providers.tsubaki_provider import TsubakiProvider

        self._providers = {
            'gpt_image': GptImageProvider(),
            'flux': FluxProvider(),
            'novelai': NovelAIProvider(),
            'tsubaki': TsubakiProvider(),
            # Gemini: not yet implemented — _get_provider() returns a specific error message
        }

    def _get_provider(self, provider_name: str) -> BaseCloudProvider:
        """获取指定的 Provider"""
        provider = self._providers.get(provider_name)
        if not provider:
            if provider_name == 'gemini':
                raise ValueError("Gemini 云端模型暂未实装，敬请期待。")
            raise ValueError(f"不支持的云端模型 Provider: {provider_name}")
        return provider

    def ping(self, url: str) -> Dict[str, Any]:
        """云端引擎不需要 URL，返回通用状态"""
        return {
            "status": "online",
            "queue_depth": 0,
            "vram_total_mb": 0,
            "vram_free_mb": 0,
            "gpu_name": "Cloud Engine",
            "temperature": 0
        }

    def scan_assets(self, url: str) -> Dict[str, list]:
        """云端引擎没有本地资产"""
        return {"checkpoints": [], "loras": [], "controlnet": []}

    def submit_task(self, payload: Dict[str, Any], url: str, client_id: Optional[str] = None) -> str:
        """
        提交任务到云端引擎

        Args:
            payload: 任务参数，必须包含 '_provider' 和 '_config' 字段
            url: 未使用（云端引擎不需要 URL）
            client_id: 未使用

        Returns:
            task_id: 任务 ID
        """
        task_id = str(uuid.uuid4())

        # 从 payload 中提取 provider 和 config
        provider_name = payload.pop('_provider', 'gpt_image')
        config = payload.pop('_config', None)

        if not config:
            raise ValueError("云端引擎任务必须提供 _config 参数")

        with self._lock:
            self._pending[task_id] = {
                'provider': provider_name,
                'config': config,
                'payload': payload
            }

        global_logger.info(f"☁️ [CloudAdapter] 任务已暂存: {task_id}, provider={provider_name}")
        return task_id

    def fetch_result(self, task_id: str, url: str, timeout: int = 600, get_all: bool = False) -> Any:
        """
        获取云端任务结果

        Args:
            task_id: 任务 ID
            url: 未使用
            timeout: 超时时间（秒）
            get_all: 是否返回全部图像

        Returns:
            任务结果（通常是图片字节流）
        """
        with self._lock:
            task_data = self._pending.pop(task_id, None)

        if not task_data:
            raise Exception(f"云端任务载荷丢失: {task_id}")

        provider_name = task_data['provider']
        config = task_data['config']
        payload = task_data['payload']

        provider = self._get_provider(provider_name)
        global_logger.info(f"☁️ [CloudAdapter] 使用 Provider: {provider_name}")

        return provider.execute(payload, config, timeout=timeout, get_all=get_all)

    def interrupt(self, url: str) -> bool:
        return True

    def listen_progress(self, url: str, client_id: str, task_id: str, progress_dict: dict, stop_event):
        pass

    def upload_asset(self, asset_bytes: bytes, filename: str, url: str) -> dict:
        return {}
