# backend/app/services/cluster/gpu_config_service.py
# GPU 实例查询服务 — 替代 api 层的裸 Model.query

from typing import List, Optional
from src.core.extensions import db
from src.models.config_model import GPUConfig


class GPUConfigService:
    """GPUConfig 统一查询服务

    api/system/ 下的 assets/probes/telemetry/diagnostic 均通过此服务
    访问 GPUConfig，禁止直接 Model.query。
    """

    @staticmethod
    def list_all(exclude_cloud: bool = True) -> List[GPUConfig]:
        """列出所有 GPU 实例"""
        q = GPUConfig.query
        if exclude_cloud:
            q = q.filter(GPUConfig.engine_type != 'cloud')
        return q.all()

    @staticmethod
    def list_active(exclude_cloud: bool = True) -> List[GPUConfig]:
        """列出活跃 GPU 实例"""
        q = GPUConfig.query.filter_by(is_active=True)
        if exclude_cloud:
            q = q.filter(GPUConfig.engine_type != 'cloud')
        return q.all()

    @staticmethod
    def get_by_id(gpu_id: int) -> Optional[GPUConfig]:
        """按 ID 获取"""
        return db.session.get(GPUConfig, gpu_id)

    @staticmethod
    def get_first(exclude_cloud: bool = True) -> Optional[GPUConfig]:
        """获取第一个实例 (任意状态)，diagnostic 全量扫描用"""
        q = GPUConfig.query
        if exclude_cloud:
            q = q.filter(GPUConfig.engine_type != 'cloud')
        return q.first()

    @staticmethod
    def get_first_active(exclude_cloud: bool = True) -> Optional[GPUConfig]:
        """获取第一个活跃实例"""
        q = GPUConfig.query.filter_by(is_active=True)
        if exclude_cloud:
            q = q.filter(GPUConfig.engine_type != 'cloud')
        return q.first()

    @staticmethod
    def count(exclude_cloud: bool = True) -> int:
        """计数"""
        q = GPUConfig.query
        if exclude_cloud:
            q = q.filter(GPUConfig.engine_type != 'cloud')
        return q.count()

    @staticmethod
    def get_cloud_gpu() -> Optional[GPUConfig]:
        """获取云端虚拟 GPUConfig（engine_type='cloud'）"""
        return GPUConfig.query.filter_by(engine_type='cloud').first()

    @staticmethod
    def create(gpu: GPUConfig) -> None:
        """新增 GPUConfig"""
        db.session.add(gpu)

    @staticmethod
    def delete(gpu: GPUConfig) -> None:
        """删除 GPUConfig"""
        db.session.delete(gpu)

    @staticmethod
    def set_default(gpu_id: int) -> Optional[GPUConfig]:
        """将指定 ComfyUI 实例设为默认，其余取消"""
        GPUConfig.query.filter_by(engine_type='comfyui').update({'is_default': False})
        gpu = db.session.get(GPUConfig, gpu_id)
        if gpu and gpu.engine_type == 'comfyui':
            gpu.is_default = True
        return gpu

    @staticmethod
    def save(gpu: GPUConfig = None) -> None:
        """提交变更"""
        db.session.commit()
