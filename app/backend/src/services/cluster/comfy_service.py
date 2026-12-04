# backend/app/services/cluster/comfy_service.py
import urllib.request
import json
import logging
from src.utils.hmac_auth import sign_request

logger = logging.getLogger(__name__)

class ComfyService:
    """
    物理探针通信防腐层 (Anti-Corruption Layer)
    所有需要直接向 ComfyUI 物理节点发起的 HTTP 请求都必须收拢到这里。
    """
    
    @staticmethod
    def get_remote_stats(gpu_url: str, timeout: int = 2) -> dict:
        """获取目标节点的显存与探针大盘数据"""
        try:
            # 1. 尝试呼叫 L-Port 高级物理探针 (带显存和温度)
            telemetry_url = f"{gpu_url}/lport/api/telemetry"
            req = urllib.request.Request(telemetry_url, headers=sign_request())
            with urllib.request.urlopen(req, timeout=timeout) as response:
                probe_data = json.loads(response.read())
                return {
                    "status": "online",
                    "ram_percent": probe_data["ram"]["percent"],
                    "ram_used_gb": probe_data["ram"]["used_gb"],
                    "ram_total_gb": probe_data["ram"]["total_gb"],
                    "gpus": probe_data["gpus"] 
                }
        except Exception as probe_e:
            logger.debug(f"高级探针未响应，降级为原生状态获取: {probe_e}")
            
            # 2. 降级：调用 ComfyUI 原生接口
            try:
                url = f"{gpu_url}/system_stats"
                req = urllib.request.Request(url)
                with urllib.request.urlopen(req, timeout=timeout) as response:
                    data = json.loads(response.read())

                sys_info = data.get("system", {})
                ram_total = sys_info.get("ram_total", 0)
                ram_free = sys_info.get("ram_free", 0)
                
                gpu_stats = [{
                    "name": dev.get("name", "Remote GPU"),
                    "vram_percent": round(((dev.get("vram_total", 0) - dev.get("vram_free", 0)) / dev.get("vram_total", 1)) * 100, 1),
                    "vram_used_gb": round((dev.get("vram_total", 0) - dev.get("vram_free", 0)) / (1024**3), 2),
                    "vram_total_gb": round(dev.get("vram_total", 0) / (1024**3), 2)
                } for dev in data.get("devices", [])]
                
                return {
                    "status": "online", 
                    "ram_percent": round(((ram_total - ram_free) / (ram_total or 1)) * 100, 1), 
                    "gpus": gpu_stats
                }
            except Exception as e:
                return {"status": "offline", "error": str(e)}

    @staticmethod
    def reboot_remote_server(gpu_url: str, timeout: int = 2) -> bool:
        """向远端节点下发重启指令"""
        try:
            req = urllib.request.Request(f"{gpu_url}/lport/api/reboot", method="POST", headers=sign_request())
            urllib.request.urlopen(req, timeout=timeout)
            return True
        except Exception as e:
            logger.warning(f"下发重启指令失败或节点已断开连接: {e}")
            # 重启接口通常会因为瞬间断开连接而抛出异常，这是正常的
            return True
        
    @staticmethod
    def interrupt_task(gpu_url: str, timeout: int = 5) -> bool:
        """向远端节点下发中断当前任务指令 (对齐 ComfyUI 原生 /interrupt 接口)"""
        try:
            url = f"{gpu_url}/interrupt"
            # ComfyUI 的 interrupt 接口是一个无 payload 的 POST 请求
            req = urllib.request.Request(url, method="POST")
            with urllib.request.urlopen(req, timeout=timeout) as response:
                if response.status == 200:
                    logger.info(f"🛑 成功下发算力中断指令至目标节点: {gpu_url}")
                    return True
                return False
        except Exception as e:
            logger.error(f"❌ 下发中断指令失败 ({gpu_url}): {e}")
            return False

    @staticmethod
    def check_comfyui_status(gpu_url: str, timeout: int = 3) -> dict:
        """
        检查 ComfyUI 服务状态（独立于 GPU 硬件状态）

        返回格式：
        {
            "comfyui_online": bool,  # ComfyUI 服务是否在线
            "queue_running": int,    # 正在执行的任务数
            "queue_pending": int,    # 等待执行的任务数
            "error": str             # 错误信息（如果有）
        }
        """
        try:
            url = f"{gpu_url}/queue"
            req = urllib.request.Request(url)
            with urllib.request.urlopen(req, timeout=timeout) as response:
                data = json.loads(response.read())
                return {
                    "comfyui_online": True,
                    "queue_running": len(data.get("queue_running", [])),
                    "queue_pending": len(data.get("queue_pending", [])),
                    "error": None
                }
        except Exception as e:
            return {
                "comfyui_online": False,
                "queue_running": 0,
                "queue_pending": 0,
                "error": str(e)
            }

    @staticmethod
    def get_queue_status(gpu_url: str, timeout: int = 3) -> dict:
        """
        获取 ComfyUI 节点的队列状态

        返回格式：
        {
            "queue_running": [...],  # 正在执行的任务列表
            "queue_pending": [...]   # 等待执行的任务列表
        }
        """
        try:
            url = f"{gpu_url}/queue"
            req = urllib.request.Request(url)
            with urllib.request.urlopen(req, timeout=timeout) as response:
                data = json.loads(response.read())
                return {
                    "queue_running": data.get("queue_running", []),
                    "queue_pending": data.get("queue_pending", [])
                }
        except Exception as e:
            logger.warning(f"⚠️ 无法获取节点队列状态 ({gpu_url}): {e}")
            # 返回空队列，调度器会认为节点离线
            raise Exception(f"节点不可达: {e}")