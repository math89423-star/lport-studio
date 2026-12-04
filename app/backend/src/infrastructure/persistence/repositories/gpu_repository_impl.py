# src/infrastructure/persistence/repositories/gpu_repository_impl.py
"""GPU 节点仓储实现"""

import json
from typing import Optional, List, Any

from src.core.extensions import db
from src.domain.cluster.entities.gpu_node import GPUNode
from src.domain.cluster.repositories.gpu_repository import GPUNodeRepository
from src.domain.cluster.value_objects.gpu_status import (
    EngineType,
    AssetInventory,
    EngineConfig,
)
# 使用旧模型（临时方案，直到 DDD 重构完成）
from src.models.config_model import GPUConfig as GPUConfigORM


class SQLAlchemyGPUNodeRepository(GPUNodeRepository):
    """GPU 节点仓储实现（SQLAlchemy）"""

    def find_by_id(self, node_id: int) -> Optional[GPUNode]:
        """根据 ID 查找节点"""
        orm = db.session.get(GPUConfigORM, node_id)
        if not orm:
            return None
        return self._to_entity(orm)

    def find_active_node(self) -> Optional[GPUNode]:
        """查找活跃的节点（优先返回 is_active=True 的节点）"""
        orm = GPUConfigORM.query.filter_by(is_active=True).first()
        if orm:
            return self._to_entity(orm)

        orm = GPUConfigORM.query.first()
        if orm:
            return self._to_entity(orm)

        return None

    def find_all_active_nodes(self) -> List[GPUNode]:
        """查找所有活跃的节点"""
        orms = GPUConfigORM.query.filter_by(is_active=True).all()
        return [self._to_entity(orm) for orm in orms]

    def find_all_nodes(self) -> List[GPUNode]:
        """查找所有节点"""
        orms = GPUConfigORM.query.all()
        return [self._to_entity(orm) for orm in orms]

    def save(self, node: GPUNode) -> GPUNode:
        """保存节点"""
        orm = db.session.get(GPUConfigORM, node.id)

        if orm:
            self._update_orm(orm, node)
        else:
            orm = self._to_orm(node)
            db.session.add(orm)

        db.session.commit()
        return self._to_entity(orm)

    def delete(self, node_id: int) -> bool:
        """删除节点"""
        orm = db.session.get(GPUConfigORM, node_id)
        if not orm:
            return False

        db.session.delete(orm)
        db.session.commit()
        return True

    def _to_entity(self, orm: GPUConfigORM) -> GPUNode:
        """ORM → 领域实体"""
        engine_config_data = self._parse_json(orm.engine_config)
        engine_config = EngineConfig.from_dict(engine_config_data) if engine_config_data else EngineConfig.default()

        asset_search_paths = self._parse_json(orm.asset_search_paths) or {}
        cached_assets_data = self._parse_json(orm.cached_assets) or {}
        cached_assets = AssetInventory.from_dict(cached_assets_data) if cached_assets_data else AssetInventory.empty()

        return GPUNode(
            id=orm.id,
            name=orm.name,
            url=orm.url,
            is_active=orm.is_active,
            description=orm.description,
            engine_type=EngineType(orm.engine_type),
            engine_config=engine_config,
            exclusive_mode=orm.exclusive_mode,
            daemon_port=orm.daemon_port,
            asset_search_paths=asset_search_paths,
            cached_assets=cached_assets,
            last_seen=orm.last_seen,
            created_at=orm.created_at,
        )

    def _to_orm(self, entity: GPUNode) -> GPUConfigORM:
        """领域实体 → ORM"""
        return GPUConfigORM(
            id=entity.id,
            name=entity.name,
            url=entity.url,
            is_active=entity.is_active,
            description=entity.description,
            engine_type=entity.engine_type.value,
            engine_config=json.dumps(entity.engine_config.to_dict(), ensure_ascii=False),
            exclusive_mode=entity.exclusive_mode,
            daemon_port=entity.daemon_port,
            asset_search_paths=json.dumps(entity.asset_search_paths, ensure_ascii=False),
            cached_assets=json.dumps(entity.cached_assets.to_dict(), ensure_ascii=False),
            last_seen=entity.last_seen,
            created_at=entity.created_at,
        )

    def _update_orm(self, orm: GPUConfigORM, entity: GPUNode):
        """更新 ORM 对象"""
        orm.name = entity.name
        orm.url = entity.url
        orm.is_active = entity.is_active
        orm.description = entity.description
        orm.engine_type = entity.engine_type.value
        orm.engine_config = json.dumps(entity.engine_config.to_dict(), ensure_ascii=False)
        orm.exclusive_mode = entity.exclusive_mode
        orm.daemon_port = entity.daemon_port
        orm.asset_search_paths = json.dumps(entity.asset_search_paths, ensure_ascii=False)
        orm.cached_assets = json.dumps(entity.cached_assets.to_dict(), ensure_ascii=False)
        orm.last_seen = entity.last_seen

    def _parse_json(self, field: Optional[str]) -> Optional[Any]:
        """解析 JSON 字段"""
        if not field:
            return None
        if isinstance(field, str):
            try:
                return json.loads(field)
            except json.JSONDecodeError:
                return None
        return field
