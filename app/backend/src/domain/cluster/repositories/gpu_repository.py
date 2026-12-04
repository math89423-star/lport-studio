# src/domain/cluster/repositories/gpu_repository.py
"""GPU 节点仓储接口"""

from abc import ABC, abstractmethod
from typing import Optional, List

from src.domain.cluster.entities.gpu_node import GPUNode


class GPUNodeRepository(ABC):
    """GPU 节点仓储接口"""

    @abstractmethod
    def find_by_id(self, node_id: int) -> Optional[GPUNode]:
        """根据 ID 查找节点"""
        pass

    @abstractmethod
    def find_active_node(self) -> Optional[GPUNode]:
        """查找活跃的节点（优先返回 is_active=True 的节点）"""
        pass

    @abstractmethod
    def find_all_active_nodes(self) -> List[GPUNode]:
        """查找所有活跃的节点"""
        pass

    @abstractmethod
    def find_all_nodes(self) -> List[GPUNode]:
        """查找所有节点"""
        pass

    @abstractmethod
    def save(self, node: GPUNode) -> GPUNode:
        """保存节点"""
        pass

    @abstractmethod
    def delete(self, node_id: int) -> bool:
        """删除节点"""
        pass
