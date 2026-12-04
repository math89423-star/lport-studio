# src/domain/cluster/entities/gpu_node.py
"""GPU 节点领域实体"""

from typing import Optional
from datetime import datetime, timedelta, timezone
from dataclasses import dataclass, field
from urllib.parse import urlparse

from src.domain.cluster.value_objects.gpu_status import (
    EngineType,
    GPUHealthStatus,
    AssetInventory,
    EngineConfig,
)


@dataclass
class GPUNode:
    """
    GPU 节点聚合根

    职责：
    1. 封装 GPU 节点的业务规则
    2. 管理节点健康状态
    3. 管理资产清单
    4. 提供节点操作方法
    """
    id: int
    name: str
    url: str
    is_active: bool
    description: Optional[str]
    engine_type: EngineType
    engine_config: EngineConfig
    exclusive_mode: bool
    daemon_port: int
    asset_search_paths: dict[str, str]
    cached_assets: AssetInventory
    last_seen: Optional[datetime]
    created_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))

    def __post_init__(self):
        """初始化后验证"""
        self._validate()

    def _validate(self):
        """业务规则验证"""
        if not self.name or len(self.name) > 50:
            raise ValueError("节点名称不能为空且不能超过 50 字符")

        if not self.url:
            raise ValueError("节点 URL 不能为空")

        # 验证 URL 格式
        try:
            parsed = urlparse(self.url)
            if not parsed.scheme or not parsed.netloc:
                raise ValueError("节点 URL 格式无效")
        except Exception as e:
            raise ValueError(f"节点 URL 格式无效: {e}")

        if self.daemon_port < 1 or self.daemon_port > 65535:
            raise ValueError("Daemon 端口必须在 1-65535 之间")

    @property
    def health_status(self) -> GPUHealthStatus:
        """
        节点健康状态

        判定规则：
        - 最近 60 秒内有过成功通信 → HEALTHY
        - 超过 60 秒未通信 → UNHEALTHY
        - 从未探测过 → UNKNOWN
        """
        if self.last_seen is None:
            return GPUHealthStatus.UNKNOWN

        # 确保 last_seen 有时区信息
        last_seen_aware = (
            self.last_seen.replace(tzinfo=timezone.utc)
            if self.last_seen.tzinfo is None
            else self.last_seen
        )

        time_since_last_seen = datetime.now(timezone.utc) - last_seen_aware

        if time_since_last_seen < timedelta(seconds=60):
            return GPUHealthStatus.HEALTHY
        else:
            return GPUHealthStatus.UNHEALTHY

    @property
    def is_healthy(self) -> bool:
        """节点是否健康"""
        return self.health_status == GPUHealthStatus.HEALTHY

    def mark_seen(self):
        """标记节点刚刚成功通信"""
        self.last_seen = datetime.now(timezone.utc)

    def activate(self):
        """激活节点"""
        self.is_active = True

    def deactivate(self):
        """停用节点"""
        self.is_active = False

    def update_engine_config(self, config: EngineConfig):
        """更新引擎配置"""
        self.engine_config = config

    def update_startup_args(self, args: str):
        """更新启动参数"""
        self.engine_config = EngineConfig(
            startup_args=args,
            api_key=self.engine_config.api_key,
            timeout=self.engine_config.timeout,
        )

    def update_cached_assets(self, assets: AssetInventory):
        """更新缓存的资产清单"""
        self.cached_assets = assets

    def get_daemon_url(self) -> str:
        """
        获取 Daemon 的完整 URL

        从 url 字段提取 host，结合 daemon_port 构建 Daemon URL

        示例：
        - url = "http://localhost:8188" -> daemon_url = "http://localhost:5001"
        - url = "http://192.168.1.100:8188" -> daemon_url = "http://192.168.1.100:5001"
        """
        parsed = urlparse(self.url)
        host = parsed.hostname or 'localhost'
        scheme = parsed.scheme or 'http'

        return f"{scheme}://{host}:{self.daemon_port}"

    def has_asset(self, asset_type: str, asset_name: str) -> bool:
        """
        检查节点是否有指定资产

        Args:
            asset_type: 资产类型（checkpoints, loras, controlnets, etc.）
            asset_name: 资产名称

        Returns:
            是否有该资产
        """
        if asset_type == "checkpoints":
            return asset_name in self.cached_assets.checkpoints
        elif asset_type == "loras":
            return asset_name in self.cached_assets.loras
        elif asset_type == "controlnets":
            return asset_name in self.cached_assets.controlnets
        elif asset_type == "upscale_models":
            return asset_name in self.cached_assets.upscale_models
        elif asset_type == "custom_nodes":
            return asset_name in self.cached_assets.custom_nodes
        else:
            return False

    def to_dict(self) -> dict:
        """转换为字典"""
        return {
            'id': self.id,
            'name': self.name,
            'url': self.url,
            'is_active': self.is_active,
            'description': self.description,
            'engine_type': self.engine_type.value,
            'engine_config': self.engine_config.to_dict(),
            'exclusive_mode': self.exclusive_mode,
            'daemon_port': self.daemon_port,
            'daemon_url': self.get_daemon_url(),
            'asset_search_paths': self.asset_search_paths,
            'cached_assets': self.cached_assets.to_dict(),
            'last_seen': self.last_seen.isoformat() if self.last_seen else None,
            'health_status': self.health_status.value,
            'is_healthy': self.is_healthy,
            'created_at': self.created_at.isoformat(),
        }
