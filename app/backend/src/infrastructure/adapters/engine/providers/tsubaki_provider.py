"""
Tsubaki Provider（占位版）

Tsubaki 专属生图 API 尚未实测（spec_pending，见 translator/tsubaki_translator.py
与 skills tsubaki_family_base.md v0.1），本 Provider 不发任何网络请求、
不扣任何费用，直接返回明确的待实测错误，避免执行侧静默失败或编造调用。

实测回填时在此实现真正的 execute() 即可，无需动 CloudAdapter/Runner 链路。
"""

from typing import Any, Dict

from src.infrastructure.adapters.engine.base_provider import BaseCloudProvider
from src.infrastructure.http import CloudEngineError, ErrorCode


class TsubakiProvider(BaseCloudProvider):
    """Tsubaki 云端 Provider（占位，零开销）"""

    def ping(self, config: Any) -> Dict[str, Any]:
        return {
            "status": "online",
            "queue_depth": 0,
            "vram_total_mb": 0,
            "vram_free_mb": 0,
            "gpu_name": "Tsubaki API (pending)",
            "temperature": 0,
        }

    def execute(self, payload: Dict[str, Any], config: Any,
                timeout: int = 120, get_all: bool = False) -> Any:
        raise CloudEngineError(
            provider="TsubakiProvider",
            code=ErrorCode.BAD_RESPONSE,
            message="Tsubaki 专属生图 API 待实测（spec_pending），暂不执行，已拦截零发送（0 扣费）",
        )
