# backend/app/api/system/gpus.py
"""
GPU 监控 API
提供 GPU 实时状态查询、显存预估、智能推荐等功能
"""
from flask import Blueprint, jsonify, request
import os
from src.services.cluster.gpu_monitor import GPUMonitor
from src.utils.logger import global_logger as logger

gpus_bp = Blueprint('gpus', __name__)

# 全局 GPU 监控器实例（无 GPU / NVML 不可用环境 graceful degrade）
if os.getenv("LPORT_SKIP_GPU_MONITOR") == "1":
    gpu_monitor = None
else:
    gpu_monitor = GPUMonitor()


@gpus_bp.route('/', methods=['GET'])
def get_gpus_status():
    """
    获取所有 GPU 的实时状态

    Returns:
        {
            "gpus": [
                {
                    "id": 0,
                    "name": "RTX 4090",
                    "total_vram": 24576,  # MB
                    "used_vram": 18636,
                    "free_vram": 5940,
                    "utilization": 85,
                    "temperature": 72,
                    "power_usage": 320,
                    "queue_length": 2,
                    "status": "healthy"  # healthy/warning/critical
                }
            ],
            "cluster_stats": {
                "total_gpus": 8,
                "total_vram": 196608,
                "avg_utilization": 68
            }
        }
    """
    if gpu_monitor is None:
        return jsonify({"status": "degraded", "message": "GPU monitor unavailable", "gpus": [], "cluster_stats": {}}), 200
    try:
        gpus_data = gpu_monitor.get_all_gpus_status()
        cluster_stats = gpu_monitor.get_cluster_stats()

        return jsonify({
            'gpus': gpus_data,
            'cluster_stats': cluster_stats
        }), 200

    except Exception as e:
        logger.error(f"获取 GPU 状态失败: {str(e)}")
        return jsonify({'error': str(e)}), 500


@gpus_bp.route('/<int:gpu_id>', methods=['GET'])
def get_gpu_status(gpu_id):
    """
    获取单个 GPU 的详细状态

    Args:
        gpu_id: GPU ID

    Returns:
        {
            "id": 0,
            "name": "RTX 4090",
            "total_vram": 24576,
            "used_vram": 18636,
            "free_vram": 5940,
            "utilization": 85,
            "temperature": 72,
            "power_usage": 320,
            "queue_length": 2,
            "status": "healthy",
            "processes": [
                {
                    "pid": 12345,
                    "name": "python",
                    "vram": 8192
                }
            ]
        }
    """
    try:
        gpu_data = gpu_monitor.get_gpu_status(gpu_id)

        if not gpu_data:
            return jsonify({'error': f'GPU {gpu_id} 不存在'}), 404

        return jsonify(gpu_data), 200

    except Exception as e:
        logger.error(f"获取 GPU {gpu_id} 状态失败: {str(e)}")
        return jsonify({'error': str(e)}), 500


@gpus_bp.route('/recommend', methods=['POST'])
def recommend_gpu():
    """
    智能推荐 GPU

    Request:
        {
            "required_vram": 12800,  # MB
            "priority": 5
        }

    Returns:
        {
            "recommended_gpu": 2,
            "reason": "显存充裕，队列为空，温度健康",
            "score": 0.85,
            "alternatives": [
                {
                    "gpu_id": 0,
                    "score": 0.72,
                    "reason": "显存充足，但队列较长"
                }
            ]
        }
    """
    try:
        data = request.get_json() or {}
        required_vram = data.get('required_vram', 0)
        priority = data.get('priority', 5)

        recommendation = gpu_monitor.recommend_gpu(required_vram, priority)

        return jsonify(recommendation), 200

    except Exception as e:
        logger.error(f"GPU 推荐失败: {str(e)}")
        return jsonify({'error': str(e)}), 500
