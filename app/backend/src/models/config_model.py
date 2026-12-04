# backend/app/models/config_model.py
import json

from src.core.extensions import db
from datetime import datetime, timedelta, timezone

class LLMConfig(db.Model):
    __tablename__ = 'llm_config'
    __table_args__ = {'extend_existing': True}

    id = db.Column(db.Integer, primary_key=True, autoincrement=True)
    name = db.Column(db.String(50), nullable=False)
    provider = db.Column(db.String(50), nullable=False, default='custom')
    provider_name = db.Column(db.String(100), nullable=True, default='')
    api_key = db.Column(db.String(200), nullable=False)
    base_url = db.Column(db.String(200), nullable=False)
    model_name = db.Column(db.String(100), nullable=False)
    is_active = db.Column(db.Boolean, default=False)
    vlm_resize_max_dim = db.Column(db.Integer, nullable=True, default=None)
    token_budget_cap = db.Column(db.Integer, nullable=True, default=None)  # 云端预算上限（token），null=不设限
    reasoning_effort = db.Column(db.String(16), nullable=True, default=None)  # 推理用力档位（opencode网关/responses），null=不指定走网关默认
    context_window = db.Column(db.Integer, nullable=True, default=None)  # 模型上下文窗口（token），null=未知；由供应商目录/静态知识表自动匹配
    llama_command = db.Column(db.Text, nullable=True)
    created_at = db.Column(db.DateTime, default=lambda: datetime.now(timezone.utc))
    updated_at = db.Column(db.DateTime, default=lambda: datetime.now(timezone.utc), onupdate=lambda: datetime.now(timezone.utc))

    def to_dict(self) -> dict:
        return {
            'id': self.id,
            'name': self.name,
            'provider': self.provider or 'custom',
            'provider_name': self.provider_name or '',
            # 只回掩码哨兵：真实 key 不下发浏览器；前端留空即保留原值
            'api_key': '••••••••' if self.api_key else '',
            'api_base': self.base_url,
            'model': self.model_name,
            'custom_model_name': self.model_name if self.provider == 'custom' else '',
            'temperature': 0.7,
            'token_budget_cap': self.token_budget_cap,  # null=不设上限
            'reasoning_effort': self.reasoning_effort,  # null=不指定走网关默认
            'context_window': self.context_window,  # null=未知
            'enabled': self.is_active,
            'vlm_resize_max_dim': self.vlm_resize_max_dim,
            'llama_command': self.llama_command or '',
            'created_at': self.created_at.isoformat() if self.created_at else None,
            'updated_at': self.updated_at.isoformat() if self.updated_at else None,
        }


class GPUConfig(db.Model):
    __tablename__ = 'gpu_configs'
    __table_args__ = {'extend_existing': True}

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(50), nullable=False)
    url = db.Column(db.String(255), nullable=False)
    is_active = db.Column(db.Boolean, default=True)
    description = db.Column(db.Text, nullable=True)

    # 标识当前节点运行的服务类型，默认且目前唯一支持的是 'comfyui'
    engine_type = db.Column(db.String(50), nullable=False, default='comfyui')
    # 预留的引擎鉴权或高级配置（如 API Key, Timeout等）
    engine_config = db.Column(db.Text, nullable=True, default='{}')

    # BUG-107: ComfyUI 占用策略
    # False(共享模式/desktop默认): 仅检查 L-Port 内部状态，忽略 ComfyUI 原生队列
    # True(独占模式/server默认): 同时检查 L-Port 内部状态 + ComfyUI /queue
    exclusive_mode = db.Column(db.Boolean, nullable=False, default=False)

    # 🆕 Daemon 端口（用于进程管理，默认 5001）
    # url 字段是 ComfyUI 的地址（如 http://localhost:8188）
    # daemon_port 是 L-Port Daemon 的端口（如 5001）
    daemon_port = db.Column(db.Integer, nullable=False, default=5001)

    # 🆕 显式配置的路径（用户手动指定，不再自动扫描）
    # models 目录路径（如 D:\ComfyUI\models）
    models_path = db.Column(db.String(500), nullable=True)
    # custom_nodes 目录路径（如 D:\ComfyUI\custom_nodes）
    custom_nodes_path = db.Column(db.String(500), nullable=True)

    # 🆕 是否为默认实例（用于参数单节点自动选择）
    is_default = db.Column(db.Boolean, default=False)

    # 保留旧字段用于兼容性（逐步废弃）
    asset_search_paths = db.Column(db.Text, nullable=True, default="{}")
    cached_assets = db.Column(db.Text, nullable=True, default="{}")

    last_seen = db.Column(db.DateTime, nullable=True)
    created_at = db.Column(db.DateTime, default=db.func.current_timestamp())

    def get_asset_paths(self) -> dict:
        """
        获取资产路径配置
        优先使用新的显式字段（models_path, custom_nodes_path）
        如果不存在则回退到旧的 asset_search_paths JSON 字段（G10 待下线，需 DB 迁移才可删列）
        """
        paths = {}

        # 优先使用新字段
        if self.models_path:
            paths['models'] = [self.models_path]
        if self.custom_nodes_path:
            paths['custom_nodes'] = [self.custom_nodes_path]

        # 如果新字段为空，回退到旧字段（G10 deprecation：记录回退以便统计迁移进度）
        if not paths:
            import warnings
            warnings.warn("GPUConfig.asset_search_paths fallback deprecated", DeprecationWarning, stacklevel=2)
            try:
                paths = json.loads(self.asset_search_paths) if self.asset_search_paths else {}
            except Exception:
                paths = {}

        return paths

    def get_cached_assets(self) -> dict:
        if not hasattr(self, '_cached_assets_parsed'):
            try:
                self._cached_assets_parsed = json.loads(self.cached_assets) if self.cached_assets else {}
            except Exception:
                self._cached_assets_parsed = {}
        return self._cached_assets_parsed

    def get_engine_config(self) -> dict:
        """获取引擎配置（包括启动参数）"""
        try: return json.loads(self.engine_config) if self.engine_config else {}
        except Exception: return {}

    def set_engine_config(self, config: dict) -> None:
        """设置引擎配置"""
        self.engine_config = json.dumps(config, ensure_ascii=False)

    def get_startup_args(self) -> str:
        """获取 ComfyUI 启动参数"""
        config = self.get_engine_config()
        return config.get('startup_args', '')

    def set_startup_args(self, args: str) -> None:
        """设置 ComfyUI 启动参数"""
        config = self.get_engine_config()
        config['startup_args'] = args
        self.set_engine_config(config)

    @property
    def is_healthy(self):
        """
        节点健康判定：最近 60 秒内有过成功通信则视为健康。
        如果 last_seen 为 None（从未探测过），返回 None 表示未知状态。
        """
        if self.last_seen is None:
            return None  # 未知状态，需要先探测
        last_seen_aware = self.last_seen.replace(tzinfo=timezone.utc) if self.last_seen.tzinfo is None else self.last_seen
        return datetime.now(timezone.utc) - last_seen_aware < timedelta(seconds=60)

    def mark_seen(self) -> None:
        """标记节点刚刚成功通信"""
        self.last_seen = datetime.now(timezone.utc)

    def get_daemon_url(self) -> str:
        """
        获取 Daemon 的完整 URL
        从 url 字段提取 host，结合 daemon_port 构建 Daemon URL

        示例：
        - url = "http://localhost:8188" -> daemon_url = "http://localhost:5001"
        - url = "http://192.168.1.100:8188" -> daemon_url = "http://192.168.1.100:5001"
        """
        from urllib.parse import urlparse

        parsed = urlparse(self.url)
        host = parsed.hostname or 'localhost'
        scheme = parsed.scheme or 'http'

        return f"{scheme}://{host}:{self.daemon_port}"

    def to_dict(self) -> dict:
        base = {c.name: getattr(self, c.name) for c in self.__table__.columns}
        # 🆕 附加计算字段
        base['is_healthy'] = self.is_healthy
        base['last_seen'] = self.last_seen.isoformat() if self.last_seen else None
        base['startup_args'] = self.get_startup_args()
        base['daemon_url'] = self.get_daemon_url()

        # 🆕 兼容前端：如果使用旧的 asset_search_paths，转换为新格式
        if not self.models_path and not self.custom_nodes_path:
            paths = self.get_asset_paths()
            base['models_path'] = paths.get('models', [None])[0] if paths.get('models') else None
            base['custom_nodes_path'] = paths.get('custom_nodes', [None])[0] if paths.get('custom_nodes') else None

        return base