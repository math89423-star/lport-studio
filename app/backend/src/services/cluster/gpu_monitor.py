# backend/app/services/cluster/gpu_monitor.py
"""
GPU 监控服务
负责收集 GPU 状态、显存使用、温度等信息
"""
import os
import sys
import platform
from typing import List, Dict, Optional
from src.utils.logger import global_logger as logger

# 尝试导入 pynvml（NVIDIA GPU 监控库）
try:
    import pynvml
    NVML_AVAILABLE = True

    # Windows 平台 NVML DLL 路径修复 (Monkey Patch)
    # pynvml 默认在 "C:\Program Files\NVIDIA Corporation\NVSMI\" 查找 nvml.dll
    # 但实际文件在 C:\Windows\System32\nvml.dll
    if sys.platform == 'win32':
        from ctypes import CDLL
        from ctypes.util import find_library

        # 保存原始函数
        _original_LoadNvmlLibrary = pynvml._LoadNvmlLibrary

        def _patched_LoadNvmlLibrary():
            """修复后的 NVML 库加载函数"""
            try:
                # 使用系统的 find_library 找到正确路径
                nvml_path = find_library('nvml')
                if nvml_path:
                    logger.info(f"[NVML] Loading nvml.dll from system path: {nvml_path}")
                    pynvml.nvmlLib = CDLL(nvml_path)
                    return
            except Exception as e:
                logger.warning(f"[NVML] Monkey Patch failed: {e}")

            # 如果失败，回退到原始函数
            logger.warning("[NVML] Falling back to original loader")
            _original_LoadNvmlLibrary()

        # 替换函数
        pynvml._LoadNvmlLibrary = _patched_LoadNvmlLibrary
        logger.info("[NVML] DLL path Monkey Patch applied successfully")

except ImportError:
    NVML_AVAILABLE = False
    logger.warning("⚠️ pynvml 未安装，GPU 监控功能将受限。安装命令: pip install nvidia-ml-py")


class GPUMonitor:
    """GPU 监控器"""

    def __init__(self, task_scheduler=None):
        self.initialized = False
        self.gpu_count = 0
        self.task_scheduler = task_scheduler  # 注入 TaskScheduler 实例

        if NVML_AVAILABLE:
            try:
                pynvml.nvmlInit()
                self.gpu_count = pynvml.nvmlDeviceGetCount()
                self.initialized = True
                logger.info(f"[GPU Monitor] Initialized successfully, detected {self.gpu_count} GPU(s)")
            except Exception as e:
                logger.error(f"[GPU Monitor] Initialization failed: {str(e)}")
        else:
            logger.warning("[GPU Monitor] NVML not available, GPU monitoring disabled")

    def get_all_gpus_status(self) -> List[Dict]:
        """
        获取所有 GPU 的状态

        Returns:
            [
                {
                    "id": 0,
                    "name": "RTX 4090",
                    "total_vram": 24576,
                    "used_vram": 18636,
                    "free_vram": 5940,
                    "utilization": 85,
                    "temperature": 72,
                    "power_usage": 320,
                    "queue_length": 0,
                    "status": "healthy"
                }
            ]
        """
        if not self.initialized:
            return self._get_mock_data()

        gpus = []
        for i in range(self.gpu_count):
            try:
                gpu_data = self._get_gpu_info(i)
                gpus.append(gpu_data)
            except Exception as e:
                logger.error(f"获取 GPU {i} 状态失败: {str(e)}")
                gpus.append(self._get_error_gpu_data(i))

        return gpus

    def get_gpu_status(self, gpu_id: int) -> Optional[Dict]:
        """
        获取单个 GPU 的详细状态

        Args:
            gpu_id: GPU ID

        Returns:
            GPU 状态字典，如果不存在返回 None
        """
        if not self.initialized:
            mock_data = self._get_mock_data()
            return mock_data[0] if gpu_id == 0 and mock_data else None

        if gpu_id < 0 or gpu_id >= self.gpu_count:
            return None

        try:
            return self._get_gpu_info(gpu_id)
        except Exception as e:
            logger.error(f"获取 GPU {gpu_id} 状态失败: {str(e)}")
            return self._get_error_gpu_data(gpu_id)

    def get_cluster_stats(self) -> Dict:
        """
        获取集群统计信息

        Returns:
            {
                "total_gpus": 8,
                "total_vram": 196608,
                "avg_utilization": 68
            }
        """
        gpus = self.get_all_gpus_status()

        if not gpus:
            return {
                "total_gpus": 0,
                "total_vram": 0,
                "avg_utilization": 0
            }

        total_vram = sum(gpu['total_vram'] for gpu in gpus)
        avg_utilization = sum(gpu['utilization'] for gpu in gpus) / len(gpus)

        return {
            "total_gpus": len(gpus),
            "total_vram": total_vram,
            "avg_utilization": round(avg_utilization, 1)
        }

    def recommend_gpu(self, required_vram: int, priority: int = 5) -> Dict:
        """
        智能推荐 GPU

        Args:
            required_vram: 需要的显存（MB）
            priority: 任务优先级（1-10）

        Returns:
            {
                "recommended_gpu": 2,
                "reason": "显存充裕，队列为空，温度健康",
                "score": 0.85,
                "alternatives": [...]
            }
        """
        gpus = self.get_all_gpus_status()

        if not gpus:
            return {
                "recommended_gpu": -1,
                "reason": "没有可用的 GPU",
                "score": 0,
                "alternatives": []
            }

        # 计算每个 GPU 的评分
        scores = []
        for gpu in gpus:
            score = self._calculate_gpu_score(gpu, required_vram)
            scores.append({
                "gpu_id": gpu['id'],
                "score": score,
                "reason": self._generate_reason(gpu, required_vram)
            })

        # 按评分排序
        scores.sort(key=lambda x: x['score'], reverse=True)

        best = scores[0]
        alternatives = scores[1:3]  # 返回前 2 个备选

        return {
            "recommended_gpu": best['gpu_id'],
            "reason": best['reason'],
            "score": best['score'],
            "alternatives": alternatives
        }

    def _get_gpu_info(self, gpu_id: int) -> Dict:
        """获取 GPU 详细信息"""
        handle = pynvml.nvmlDeviceGetHandleByIndex(gpu_id)

        # 基本信息
        name = pynvml.nvmlDeviceGetName(handle)
        if isinstance(name, bytes):
            name = name.decode('utf-8')

        # 显存信息
        mem_info = pynvml.nvmlDeviceGetMemoryInfo(handle)
        total_vram = mem_info.total // (1024 * 1024)  # 转换为 MB
        used_vram = mem_info.used // (1024 * 1024)
        free_vram = mem_info.free // (1024 * 1024)

        # 利用率
        try:
            utilization = pynvml.nvmlDeviceGetUtilizationRates(handle)
            gpu_util = utilization.gpu
        except Exception as e:
            self.logger.debug(f"获取 GPU {gpu_id} 利用率失败: {e}")
            gpu_util = 0

        # 温度
        try:
            temperature = pynvml.nvmlDeviceGetTemperature(handle, pynvml.NVML_TEMPERATURE_GPU)
        except Exception as e:
            self.logger.debug(f"获取 GPU {gpu_id} 温度失败: {e}")
            temperature = 0

        # 功耗
        try:
            power_usage = pynvml.nvmlDeviceGetPowerUsage(handle) // 1000  # 转换为 W
        except Exception as e:
            self.logger.debug(f"获取 GPU {gpu_id} 功耗失败: {e}")
            power_usage = 0

        # 计算状态
        vram_usage_percent = (used_vram / total_vram * 100) if total_vram > 0 else 0
        status = self._determine_status(vram_usage_percent, temperature, gpu_util)

        # 从 TaskScheduler 获取队列长度
        queue_length = 0
        if self.task_scheduler:
            try:
                queue_info = self.task_scheduler.get_queue_depth()
                queue_length = queue_info.get("queued", 0)
            except Exception as e:
                logger.warning(f"获取队列长度失败: {str(e)}")

        return {
            "id": gpu_id,
            "name": name,
            "total_vram": total_vram,
            "used_vram": used_vram,
            "free_vram": free_vram,
            "utilization": gpu_util,
            "temperature": temperature,
            "power_usage": power_usage,
            "queue_length": queue_length,
            "status": status
        }

    def _determine_status(self, vram_percent: float, temperature: int, utilization: int) -> str:
        """
        判断 GPU 状态

        Returns:
            "healthy" | "warning" | "critical"
        """
        # 显存爆满或温度过高
        if vram_percent >= 95 or temperature >= 85:
            return "critical"

        # 显存紧张或温度较高
        if vram_percent >= 80 or temperature >= 75:
            return "warning"

        return "healthy"

    def _calculate_gpu_score(self, gpu: Dict, required_vram: int) -> float:
        """
        计算 GPU 评分

        评分因素：
        - 显存充足度 (40%)
        - 队列长度 (30%)
        - 温度健康度 (20%)
        - 利用率 (10%)
        """
        # 显存充足度
        free_vram = gpu['free_vram']
        if free_vram < required_vram:
            vram_score = 0  # 显存不足，直接淘汰
        else:
            vram_score = min(1.0, (free_vram - required_vram) / gpu['total_vram'])

        # 队列长度
        queue_length = gpu.get('queue_length', 0)
        queue_score = 1 / (1 + queue_length)

        # 温度健康度
        temperature = gpu['temperature']
        if temperature >= 85:
            temp_score = 0
        else:
            temp_score = 1 - (temperature / 90)

        # 利用率（越低越好）
        utilization = gpu['utilization']
        util_score = 1 - (utilization / 100)

        # 综合评分
        total_score = (
            vram_score * 0.4 +
            queue_score * 0.3 +
            temp_score * 0.2 +
            util_score * 0.1
        )

        return round(total_score, 2)

    def _generate_reason(self, gpu: Dict, required_vram: int) -> str:
        """生成推荐理由"""
        reasons = []

        free_vram = gpu['free_vram']
        if free_vram < required_vram:
            return "显存不足"
        elif free_vram > required_vram * 2:
            reasons.append("显存充裕")
        else:
            reasons.append("显存充足")

        queue_length = gpu.get('queue_length', 0)
        if queue_length == 0:
            reasons.append("队列为空")
        elif queue_length <= 2:
            reasons.append("队列较短")
        else:
            reasons.append("队列较长")

        temperature = gpu['temperature']
        if temperature < 60:
            reasons.append("温度健康")
        elif temperature < 75:
            reasons.append("温度正常")
        else:
            reasons.append("温度较高")

        return "，".join(reasons)

    def _get_mock_data(self) -> List[Dict]:
        """获取模拟数据（用于没有 GPU 或 NVML 不可用的情况）"""
        return [
            {
                "id": 0,
                "name": "Mock GPU (NVML 不可用)",
                "total_vram": 24576,
                "used_vram": 8192,
                "free_vram": 16384,
                "utilization": 30,
                "temperature": 65,
                "power_usage": 150,
                "queue_length": 0,
                "status": "healthy"
            }
        ]

    def _get_error_gpu_data(self, gpu_id: int) -> Dict:
        """获取错误状态的 GPU 数据"""
        return {
            "id": gpu_id,
            "name": f"GPU-{gpu_id} (错误)",
            "total_vram": 0,
            "used_vram": 0,
            "free_vram": 0,
            "utilization": 0,
            "temperature": 0,
            "power_usage": 0,
            "queue_length": 0,
            "status": "critical"
        }

    def __del__(self):
        """清理资源"""
        if self.initialized and NVML_AVAILABLE:
            try:
                pynvml.nvmlShutdown()
            except Exception:
                pass
