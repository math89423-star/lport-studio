# backend/app/utils/hardware.py
# 功能描述：
# 封装读取本地硬件状态（CPU, 内存, GPU）的方法

from typing import Dict, Any, List
import psutil
from src.utils.logger import global_logger

try:
    import pynvml
    NVML_AVAILABLE = True
except ImportError:
    NVML_AVAILABLE = False

class HardwareMonitor:
    @staticmethod
    def get_local_stats() -> Dict[str, Any]:
        """获取运行 Flask 的本机 (4060 笔记本) 的状态"""
        # CPU 和 内存
        cpu_percent = psutil.cpu_percent(interval=0.1)
        ram = psutil.virtual_memory()
        
        stats = {
            "cpu_percent": round(cpu_percent, 1),
            "ram_percent": round(ram.percent, 1),
            "ram_used_gb": round(ram.used / (1024**3), 2),
            "ram_total_gb": round(ram.total / (1024**3), 2),
            "gpus": []
        }

        # GPU (NVIDIA)
        if NVML_AVAILABLE:
            try:
                pynvml.nvmlInit()
                device_count = pynvml.nvmlDeviceGetCount()
                for i in range(device_count):
                    handle = pynvml.nvmlDeviceGetHandleByIndex(i)
                    name = pynvml.nvmlDeviceGetName(handle)
                    # 兼容 pynvml 不同版本的返回值 (bytes 或 str)
                    if isinstance(name, bytes):
                        name = name.decode('utf-8')
                    meminfo = pynvml.nvmlDeviceGetMemoryInfo(handle)
                    utilization = pynvml.nvmlDeviceGetUtilizationRates(handle)

                    stats["gpus"].append({
                        "name": name,
                        "vram_percent": round((meminfo.used / meminfo.total) * 100, 1),
                        "vram_used_gb": round(meminfo.used / (1024**3), 2),
                        "vram_total_gb": round(meminfo.total / (1024**3), 2),
                        "utilization_percent": utilization.gpu
                    })
                pynvml.nvmlShutdown()
            except Exception as e:
                global_logger.error(f"无法读取本地 GPU 信息: {e}", exc_info=True)

        return stats
    

# 专门为了 desktop 模式的诊断页面提供本机显卡快照
def get_gpu_info() -> Dict[str, Any]:
    """专供 desktop 模式获取本机首张显卡真实硬件信息 (返回 MB)"""
    if NVML_AVAILABLE:
        try:
            pynvml.nvmlInit()
            handle = pynvml.nvmlDeviceGetHandleByIndex(0)
            name = pynvml.nvmlDeviceGetName(handle)
            # 兼容 pynvml 不同版本的返回值 (bytes 或 str)
            if isinstance(name, bytes):
                name = name.decode('utf-8')
                
            meminfo = pynvml.nvmlDeviceGetMemoryInfo(handle)
            pynvml.nvmlShutdown()
            
            return {
                "gpu_name": name,
                "vram_total": meminfo.total // (1024 * 1024),
                "vram_free": meminfo.free // (1024 * 1024)
            }
        except Exception as e:
            global_logger.error(f"desktop 硬件获取异常: {e}", exc_info=True)

    return {
        "gpu_name": "未检测到独立显卡 (或 NVML 未安装)",
        "vram_total": 8192,
        "vram_free": 8192
    }