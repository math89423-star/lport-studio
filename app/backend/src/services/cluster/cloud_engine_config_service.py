# backend/app/services/cluster/cloud_engine_config_service.py
# 云端引擎配置服务 — 替代 api/settings/settings_cloud_engine.py 中的裸 Model.query

from typing import List, Optional
from src.core.extensions import db
from src.models.cloud_engine_config_model import CloudEngineConfig
from src.models.config_model import GPUConfig


CLOUD_ENGINE_TYPE = 'cloud'


class CloudEngineConfigService:
    """CloudEngineConfig 统一查询 + upsert 虚拟 GPUConfig"""

    @staticmethod
    def list_all() -> List[CloudEngineConfig]:
        return CloudEngineConfig.query.all()

    @staticmethod
    def get_by_id(config_id: int) -> Optional[CloudEngineConfig]:
        return db.session.get(CloudEngineConfig, config_id)

    @staticmethod
    def get_cloud_gpu() -> Optional[GPUConfig]:
        return GPUConfig.query.filter_by(engine_type=CLOUD_ENGINE_TYPE).first()

    @staticmethod
    def create(config: CloudEngineConfig) -> None:
        db.session.add(config)

    @staticmethod
    def delete(config: CloudEngineConfig) -> None:
        db.session.delete(config)

    @staticmethod
    def save() -> None:
        db.session.commit()

    @staticmethod
    def rollback() -> None:
        db.session.rollback()

    @staticmethod
    def deactivate_all() -> None:
        CloudEngineConfig.query.update({CloudEngineConfig.is_active: False})

    @staticmethod
    def upsert_virtual_gpu(config: CloudEngineConfig) -> None:
        """激活云端配置时，自动创建/更新对应的虚拟 GPUConfig"""
        gpu = GPUConfig.query.filter_by(engine_type=CLOUD_ENGINE_TYPE).first()
        if not gpu:
            gpu = GPUConfig(
                name=config.name,
                url=config.base_url,
                engine_type=CLOUD_ENGINE_TYPE,
                is_active=True,
                description=f'云端引擎 ({config.provider})',
            )
            db.session.add(gpu)
        else:
            gpu.name = config.name
            gpu.url = config.base_url
            gpu.is_active = True
            gpu.description = f'云端引擎 ({config.provider})'

    @staticmethod
    def deactivate_virtual_gpu() -> None:
        gpu = GPUConfig.query.filter_by(engine_type=CLOUD_ENGINE_TYPE).first()
        if gpu:
            gpu.is_active = False
