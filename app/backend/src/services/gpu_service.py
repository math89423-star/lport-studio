# backend/app/services/gpu_service.py
"""
GPU 服务层

职责：
- 封装 GPU 配置的查询逻辑
- 提供统一的 GPU 获取接口
- 解耦 API 层和数据库模型层
"""

from typing import Optional
from src.models.config_model import GPUConfig
from src.utils.logger import global_logger


class GPUService:
    """GPU 配置服务"""

    @staticmethod
    def get_active_gpu() -> Optional[GPUConfig]:
        """
        获取活跃的 GPU 配置

        优先返回标记为 is_active=True 的 GPU，
        如果没有活跃的 GPU，返回第一个可用的 GPU。

        Returns:
            GPUConfig 对象，如果没有可用的 GPU 则返回 None
        """
        # 只查询真实的本地探针，排除云端图像
        gpu = GPUConfig.query.filter(GPUConfig.engine_type != 'cloud').filter_by(is_active=True).first()
        if gpu:
            global_logger.debug(f"找到活跃 GPU: {gpu.name} ({gpu.url})")
            return gpu

        gpu = GPUConfig.query.filter(GPUConfig.engine_type != 'cloud').first()
        if gpu:
            global_logger.debug(f"未找到活跃 GPU，使用第一个可用 GPU: {gpu.name} ({gpu.url})")
        else:
            global_logger.warning("未找到任何可用的 GPU 配置")

        return gpu

    @staticmethod
    def get_gpu_by_id(gpu_id: int) -> Optional[GPUConfig]:
        """
        根据 ID 获取 GPU 配置

        Args:
            gpu_id: GPU 配置 ID

        Returns:
            GPUConfig 对象，如果不存在则返回 None
        """
        from src.core.extensions import db
        gpu = db.session.get(GPUConfig, gpu_id)
        if not gpu:
            global_logger.warning(f"GPU ID {gpu_id} 不存在")
        return gpu

    @staticmethod
    def get_all_active_gpus() -> list:
        """
        获取所有活跃的 GPU 配置

        Returns:
            GPUConfig 对象列表
        """
        # 只查询真实的本地探针，排除云端图像
        gpus = GPUConfig.query.filter(GPUConfig.engine_type != 'cloud').filter_by(is_active=True).all()
        global_logger.debug(f"找到 {len(gpus)} 个活跃 GPU")
        return gpus

    @staticmethod
    def validate_gpu_available(gpu: Optional[GPUConfig]) -> tuple:
        """
        验证 GPU 是否可用

        Args:
            gpu: GPUConfig 对象或 None

        Returns:
            (is_valid: bool, error_message: str)
        """
        if not gpu:
            return False, "无可用的 GPU 配置"

        if not gpu.url:
            return False, f"GPU {gpu.name} 的 URL 未配置"

        return True, ""
