# infrastructure/adapters/engine/__init__.py
"""
引擎适配器模块

提供统一的引擎适配器接口和工厂类。
支持的引擎：
- ComfyUI：本地 ComfyUI 节点
- Cloud：统一云端引擎（内部通过 Provider 分发到 gpt_image / flux / gemini 等）
"""

from .base_adapter import BaseEngineAdapter
from .base_provider import BaseCloudProvider
from .comfyui_adapter import ComfyUIAdapter
from .cloud_adapter import CloudAdapter


class AdapterFactory:
    """引擎适配器工厂"""

    _adapters = {
        'comfyui': ComfyUIAdapter(),
        'cloud': CloudAdapter(),
    }

    @classmethod
    def get_adapter(cls, engine_type: str) -> BaseEngineAdapter:
        """
        获取引擎适配器

        Args:
            engine_type: 引擎类型（comfyui, cloud）
                         兼容旧枚举：gpt_image / cloud_image / replicate 均映射到 cloud

        Returns:
            BaseEngineAdapter: 引擎适配器实例

        Raises:
            ValueError: 不支持的引擎类型
        """
        et = (engine_type or '').lower()
        # 云端 provider 别名统一映射到 cloud
        if et in {'gpt_image', 'cloud_image', 'replicate', 'flux', 'gemini'}:
            et = 'cloud'
        # 本地 ComfyUI 实例别名统一映射到 comfyui（兼容旧数据 engine_type='local'）
        if et in {'local'}:
            et = 'comfyui'

        adapter = cls._adapters.get(et)
        if not adapter:
            raise ValueError(f"不支持的引擎类型: {engine_type}")
        return adapter

    @classmethod
    def register_adapter(cls, engine_type: str, adapter: BaseEngineAdapter):
        cls._adapters[engine_type.lower()] = adapter


__all__ = [
    'BaseEngineAdapter',
    'BaseCloudProvider',
    'ComfyUIAdapter',
    'CloudAdapter',
    'AdapterFactory',
]
