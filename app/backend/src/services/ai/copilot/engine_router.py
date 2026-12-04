# backend/app/services/ai/copilot/engine_router.py
"""
EngineRouter - 引擎路由器

职责:
- 基于 intent + GPU 状态决定使用哪个引擎
- v1 只实装 comfyui_local
"""

from typing import Dict, Any


class EngineRouter:
    """引擎路由器 - 支持本地引擎（ComfyUI）和云端引擎（GPT-Image 等）"""

    @classmethod
    def select(
        cls,
        intent: Dict[str, Any],
        gpu_status: Dict[str, Any] = None
    ) -> str:
        target = intent.get("target_engine")
        if target in ("cloud", "gpt_image"):
            return "cloud"
        return "comfyui_local"
