# src/domain/cluster/services/health_checker.py
"""健康检查领域服务"""

from typing import List
from src.domain.cluster.entities.gpu_node import GPUNode
from src.utils.logger import global_logger


class HealthChecker:
    """
    健康检查领域服务

    职责：检查 GPU 节点的健康状态
    """

    @staticmethod
    def check_cluster_health(nodes: List[GPUNode]) -> dict:
        """
        检查集群健康状态

        Args:
            nodes: GPU 节点列表

        Returns:
            集群健康状态摘要
        """
        if not nodes:
            return {
                "total_nodes": 0,
                "healthy_nodes": 0,
                "unhealthy_nodes": 0,
                "unknown_nodes": 0,
                "health_rate": 0.0,
                "status": "no_nodes",
            }

        healthy_count = sum(1 for node in nodes if node.is_healthy)
        unhealthy_count = sum(
            1 for node in nodes if node.health_status.value == "unhealthy"
        )
        unknown_count = sum(
            1 for node in nodes if node.health_status.value == "unknown"
        )

        health_rate = healthy_count / len(nodes) if nodes else 0.0

        # 判断集群状态
        if health_rate >= 0.8:
            status = "healthy"
        elif health_rate >= 0.5:
            status = "degraded"
        else:
            status = "critical"

        return {
            "total_nodes": len(nodes),
            "healthy_nodes": healthy_count,
            "unhealthy_nodes": unhealthy_count,
            "unknown_nodes": unknown_count,
            "health_rate": round(health_rate * 100, 2),
            "status": status,
        }

    @staticmethod
    def get_unhealthy_nodes(nodes: List[GPUNode]) -> List[GPUNode]:
        """
        获取不健康的节点

        Args:
            nodes: GPU 节点列表

        Returns:
            不健康的节点列表
        """
        return [node for node in nodes if not node.is_healthy]

    @staticmethod
    def should_alert(nodes: List[GPUNode], threshold: float = 0.5) -> bool:
        """
        判断是否应该发出告警

        Args:
            nodes: GPU 节点列表
            threshold: 健康率阈值（默认 50%）

        Returns:
            是否应该告警
        """
        if not nodes:
            return True

        healthy_count = sum(1 for node in nodes if node.is_healthy)
        health_rate = healthy_count / len(nodes)

        should_alert = health_rate < threshold

        if should_alert:
            global_logger.warning(
                f"集群健康率 {health_rate*100:.1f}% 低于阈值 {threshold*100:.1f}%"
            )

        return should_alert
