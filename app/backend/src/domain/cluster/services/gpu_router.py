# domain/cluster/services/gpu_router.py
"""
GPU 智能路由器（领域服务）

职责：
- 根据资产需求和负载选择最佳 GPU 节点
- 支持双模式部署（Desktop/Server）
- 并发探测节点可用性和资产匹配
- 负载感知调度，选择负载最低的节点
"""
import urllib.request
import json
import concurrent.futures
from typing import Dict, Any, List, Optional, Set
from logging import Logger

from src.services.workflow.workflow_analyzer import WorkflowAnalyzer
from src.services.cluster.health_watchdog import GPUWatchdog
from src.models.config_model import GPUConfig
from src.models.task_log import TaskLog
from src.core.extensions import db
from src.utils.logger import global_logger, get_task_logger
from src.infrastructure.observability import trace_span


class GPURouter:
    """GPU 智能路由器：负载感知 + 资产匹配"""

    @staticmethod
    def probe_gpu_health(gpu_url: str, timeout: float = 3.0) -> bool:
        """
        探测 GPU 节点健康状态

        Args:
            gpu_url: GPU 节点 URL
            timeout: 超时时间（秒）

        Returns:
            True 如果节点在线，False 如果离线
        """
        try:
            req = urllib.request.Request(f"{gpu_url}/system_stats")
            urllib.request.urlopen(req, timeout=timeout)
            return True
        except Exception:
            return False

    @staticmethod
    def get_gpu_load(gpu_url: str, timeout: float = 2.0) -> float:
        """
        获取 GPU 节点当前负载（队列深度）

        Args:
            gpu_url: GPU 节点 URL
            timeout: 超时时间（秒）

        Returns:
            队列深度（pending + running），失败时返回 inf
        """
        try:
            req = urllib.request.Request(f"{gpu_url}/queue")
            resp = urllib.request.urlopen(req, timeout=timeout)
            queue_data = json.loads(resp.read())
            pending = len(queue_data.get("queue_pending", []))
            running = len(queue_data.get("queue_running", []))
            return pending + running
        except Exception as e:
            global_logger.warning(f"获取 GPU 负载失败 ({gpu_url}): {e}")
            return float('inf')

    @staticmethod
    def find_best_gpu(
        required_assets: Dict[str, Set[str]],
        task_id: Optional[str] = None,
        exclude_gpu_ids: Optional[List[int]] = None
    ) -> GPUConfig:
        """
        查找最佳 GPU 节点（智能路由核心方法）

        流程：
        1. 并发探测所有活跃节点的资产可用性
        2. 筛选出满足资产需求的候选节点
        3. 对候选节点进行负载评分
        4. 选择负载最低的节点

        Args:
            required_assets: 任务所需资产
                {
                    "custom_nodes": set(),
                    "checkpoints": set(),
                    "loras": set(),
                    "controlnets": set(),
                    "upscale_models": set()
                }
            task_id: 任务 ID（用于日志记录）
            exclude_gpu_ids: 排除的 GPU ID 列表（故障转移时使用）

        Returns:
            最佳 GPU 节点配置对象

        Raises:
            ValueError: 无可用节点或无节点满足资产需求
        """
        exclude_ids = set(exclude_gpu_ids or [])
        # 只查询真实的本地探针，排除云端图像
        active_gpus = GPUConfig.query.filter(GPUConfig.engine_type != 'cloud').filter_by(is_active=True).all()
        active_gpus = [g for g in active_gpus if g.id not in exclude_ids]

        # 根据是否传入 task_id 动态决定日志句柄
        log_handler: Logger = get_task_logger(task_id=task_id) if task_id else global_logger

        if not active_gpus:
            raise ValueError("全网无可用 GPU 节点。" +
                           (f" (已排除故障节点: {exclude_ids})" if exclude_ids else ""))

        gpu_data_list = [{'id': g.id, 'name': g.name, 'url': g.url} for g in active_gpus]

        def check_gpu(gpu_data: Dict[str, Any]) -> Optional[int]:
            """
            检查单个 GPU 节点是否满足资产需求

            Args:
                gpu_data: GPU 节点数据 {'id', 'name', 'url'}

            Returns:
                GPU ID 如果满足需求，None 如果不满足
            """
            try:
                req = urllib.request.Request(f"{gpu_data['url']}/object_info")
                response = urllib.request.urlopen(req, timeout=3.0)
                object_info = json.loads(response.read())

                # 检查自定义节点
                if any(n not in object_info for n in required_assets["custom_nodes"]):
                    return None

                def check_asset(node_types: List[str], param_key: str, required_set: Set[str]) -> bool:
                    """检查节点是否包含所需资产"""
                    if not required_set:
                        return True
                    available = set()
                    for n_name, n_data in object_info.items():
                        if n_name in node_types:
                            for cat in ["required", "optional"]:
                                inputs = n_data.get("input", {}).get(cat, {})
                                if param_key in inputs:
                                    val = inputs[param_key]
                                    choices = val[0] if isinstance(val, list) and isinstance(val[0], list) else (val[1].get("options", []) if isinstance(val, list) and len(val) > 1 and val[0] == "COMBO" else [])
                                    available.update(str(c) for c in choices)
                    return required_set.issubset(available)

                # 检查各类资产
                if not check_asset(["CheckpointLoaderSimple", "CheckpointLoader"], "ckpt_name", required_assets["checkpoints"]):
                    return None
                if not check_asset(["LoraLoader"], "lora_name", required_assets["loras"]):
                    return None
                if not check_asset(["ControlNetLoader", "ControlNetLoaderAdvanced"], "control_net_name", required_assets["controlnets"]):
                    return None
                if not check_asset(["UpscaleModelLoader"], "model_name", required_assets["upscale_models"]):
                    return None

                return gpu_data['id']
            except Exception as e:
                log_handler.warning(f"节点 {gpu_data['name']} 探测失败: {e}")
                return None

        # 单机模式：逐个串行探测（原多线程并发已删；单机节点少，直调即可）
        candidates_ids: List[int] = []
        for gd in (gpu_data_list or []):
            try:
                res = check_gpu(gd)
            except Exception as e:
                global_logger.warning(f"⚠️ [GPU 路由器] 节点探测异常，已忽略: {e}")
                continue
            if res:
                candidates_ids.append(res)

        if not candidates_ids:
            raise ValueError(f"智能路由熔断：全网没有任何机器同时具备所需资产 (Checkpoints:{required_assets['checkpoints']}, Loras:{required_assets['loras']})")

        # 对候选节点进行负载评分
        candidate_gpus = [g for g in active_gpus if g.id in candidates_ids]
        scored: List[tuple[GPUConfig, float]] = []

        def score_gpu(gpu: GPUConfig) -> tuple[GPUConfig, float]:
            """
            对 GPU 节点进行负载评分

            从 GPUWatchdog 的内存快照获取精准负载与显存，避免现场发请求阻断流程
            """
            snapshot = GPUWatchdog.get_snapshot()
            gpu_state = snapshot.get(gpu.id, {})

            # 如果心跳丢失，给予惩罚性负载值
            if gpu_state.get("status") == "offline":
                return (gpu, float('inf'))
            load = gpu_state.get("queue_depth", 0)

            # 逻辑预留：这里可以加入 VRAM 校验
            # if required_vram_mb > gpu_state.get("vram_free_mb", 0):
            #     return (gpu, float('inf'))  # 显存不足，拒绝路由

            return (gpu, load)

        for gpu in candidate_gpus:
            scored.append(score_gpu(gpu))

        try:
            db.session.commit()
        except Exception:
            db.session.rollback()

        # 按负载排序，选择负载最低的节点
        scored.sort(key=lambda x: x[1])
        best_gpu, best_load = scored[0]

        if best_load == float('inf'):
            raise ValueError("所有候选 GPU 节点的队列接口均不可达。")

        log_handler.info(
            f"📊 负载感知路由结果: " +
            " | ".join(f"{g.name}={l}" for g, l in scored) +
            f" → 选中: {best_gpu.name} (负载:{best_load})"
        )

        return best_gpu

    @staticmethod
    def route_workflow(task: TaskLog, workflow_json: Dict[str, Any], current_server_url: str) -> str:
        """
        为任务路由工作流到最佳 GPU 节点

        Args:
            task: 任务对象
            workflow_json: 工作流 JSON
            current_server_url: 当前服务器 URL（未使用）

        Returns:
            目标 GPU 节点的 URL

        Raises:
            ValueError: 指定的 GPU 节点不存在或已离线
        """
        task_log = get_task_logger(task_id=task.id)
        if task.gpu_id == -1 or task.gpu_id is None or str(task.gpu_id).lower() == 'auto':
            # 自动路由：提取资产需求并查找最佳节点
            required_assets = WorkflowAnalyzer.extract_required_assets(workflow_json)
            best_gpu = GPURouter.find_best_gpu(required_assets, task_id=task.id)

            task.gpu_id = best_gpu.id
            db.session.commit()

            task_log.info(f"🚀 任务 #{task.id} 智能路由 -> {best_gpu.name} (ID:{best_gpu.id})")
            return best_gpu.url
        else:
            # 手动指定节点
            gpu = GPUConfig.query.get(task.gpu_id)
            if not gpu:
                raise ValueError("指定的 GPU 节点不存在或已离线。")
            return gpu.url
