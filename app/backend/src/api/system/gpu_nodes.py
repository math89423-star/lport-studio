# src/api/system/gpu_nodes.py
"""GPU 节点 API（DDD 架构）"""

from flask import Blueprint, jsonify
from src.core.container import container
from src.utils.logger import global_logger

gpu_nodes_bp = Blueprint('gpu_nodes_ddd', __name__, url_prefix='/api/gpu-nodes')


@gpu_nodes_bp.route('/', methods=['GET'])
def list_gpu_nodes():
    """列出所有 GPU 节点"""
    try:
        repository = container.gpu_node_repository
        nodes = repository.find_all_nodes()

        return jsonify({
            "data": [node.to_dict() for node in nodes],
            "total": len(nodes)
        }), 200

    except Exception as e:
        global_logger.error(f"列出 GPU 节点失败: {e}", exc_info=True)
        return jsonify({"error": str(e)}), 500


@gpu_nodes_bp.route('/<int:node_id>', methods=['GET'])
def get_gpu_node(node_id: int):
    """获取 GPU 节点详情"""
    try:
        repository = container.gpu_node_repository
        node = repository.find_by_id(node_id)

        if not node:
            return jsonify({"error": f"节点不存在: {node_id}"}), 404

        return jsonify({"data": node.to_dict()}), 200

    except Exception as e:
        global_logger.error(f"获取 GPU 节点失败: {e}", exc_info=True)
        return jsonify({"error": str(e)}), 500


@gpu_nodes_bp.route('/active', methods=['GET'])
def get_active_gpu_node():
    """获取活跃的 GPU 节点"""
    try:
        repository = container.gpu_node_repository
        node = repository.find_active_node()

        if not node:
            return jsonify({"error": "没有可用的 GPU 节点"}), 404

        return jsonify({"data": node.to_dict()}), 200

    except Exception as e:
        global_logger.error(f"获取活跃 GPU 节点失败: {e}", exc_info=True)
        return jsonify({"error": str(e)}), 500


@gpu_nodes_bp.route('/<int:node_id>/health-check', methods=['POST'])
def health_check_gpu_node(node_id: int):
    """对 GPU 节点进行健康检查"""
    try:
        repository = container.gpu_node_repository
        node = repository.find_by_id(node_id)

        if not node:
            return jsonify({"error": f"节点不存在: {node_id}"}), 404

        # 标记节点为已见（模拟健康检查）
        node.mark_seen()

        # 保存更新
        repository.save(node)

        return jsonify({
            "data": {
                "node_id": node.id,
                "health_status": node.health_status.value,
                "is_healthy": node.is_healthy,
                "last_seen": node.last_seen.isoformat() if node.last_seen else None
            }
        }), 200

    except Exception as e:
        global_logger.error(f"健康检查失败: {e}", exc_info=True)
        return jsonify({"error": str(e)}), 500


@gpu_nodes_bp.route('/cluster/health', methods=['GET'])
def get_cluster_health():
    """获取集群健康状态"""
    try:
        from src.domain.cluster.services.health_checker import HealthChecker

        repository = container.gpu_node_repository
        nodes = repository.find_all_nodes()

        health_summary = HealthChecker.check_cluster_health(nodes)

        return jsonify({"data": health_summary}), 200

    except Exception as e:
        global_logger.error(f"获取集群健康状态失败: {e}", exc_info=True)
        return jsonify({"error": str(e)}), 500
