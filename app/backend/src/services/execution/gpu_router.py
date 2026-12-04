"""
DEPRECATED: This module has been moved to domain.cluster.services.gpu_router

Please update your imports:
  from src.services.execution.gpu_router import GPURouter
  ↓
  from src.domain.cluster.services.gpu_router import GPURouter
"""
import warnings

# 兼容导入
from src.domain.cluster.services.gpu_router import GPURouter

warnings.warn(
    "services.execution.gpu_router is deprecated, use domain.cluster.services.gpu_router",
    DeprecationWarning,
    stacklevel=2
)

__all__ = ['GPURouter']
