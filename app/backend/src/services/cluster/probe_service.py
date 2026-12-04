# backend/app/services/cluster/probe_service.py
# 探针服务 — 替代 api/system/probes.py 中的业务逻辑

import json
import os
import socket
import urllib.request
from urllib.parse import urlparse
from typing import Optional, List, Dict, Any

from src.models.config_model import GPUConfig
from src.utils.hmac_auth import sign_request


class ProbeService:
    """探针数据组装 + ComfyUI 生命周期管理"""

    # ── 数据组装 ──────────────────────────────────────────

    @staticmethod
    def _check_host_reachable(url: str, timeout: float = 2.0) -> bool:
        """
        TCP 连通性测试：只要能完成三次握手或收到端口拒绝，
        就说明 Host 在线。只有超时才判为不可达。
        """
        try:
            parsed = urlparse(url)
            host = parsed.hostname or "127.0.0.1"
            port = parsed.port or (443 if parsed.scheme == 'https' else 80)
            with socket.create_connection((host, port), timeout=timeout):
                return True
        except ConnectionRefusedError:
            return True
        except OSError:
            return False

    @staticmethod
    def _check_disk_accessible(gpu: GPUConfig) -> bool:
        """检查配置的资产路径是否在文件系统上真实存在"""
        paths = gpu.get_asset_paths() or {}
        for key in ('models', 'custom_nodes'):
            for p in paths.get(key, []):
                if p and os.path.exists(p):
                    return True
        return False

    @staticmethod
    def _build_base(gpu: GPUConfig, snapshot: dict) -> Dict[str, Any]:
        """GPU → 基础探针 dict（summary 和 detail 共用核心）"""
        status_info = snapshot.get(gpu.id, {})

        # Host 可达：TCP 连通优先，防火墙丢包时降级检查磁盘路径
        host_reachable = (
            ProbeService._check_host_reachable(gpu.url)
            or ProbeService._check_disk_accessible(gpu)
        )

        return {
            "id": str(gpu.id),
            "name": gpu.name,
            "status": status_info.get("status", "offline"),
            "gpu_status": status_info.get("gpu_status", "offline"),
            "comfyui_status": status_info.get("comfyui_status", "offline"),
            "host_reachable": host_reachable,
            "url": gpu.url,
            "is_active": gpu.is_active,
            "gpu_info": {
                "name": status_info.get("gpu_name", "Unknown"),
                "vram_total": status_info.get("vram_total_mb", 0),
                "vram_used": status_info.get("vram_used_mb", 0),
                "temperature": status_info.get("temperature", 0),
            },
            "queue_depth": status_info.get("queue_depth", 0),
            "last_heartbeat": status_info.get("last_seen", None),
        }

    @staticmethod
    def build_probe_summary(gpu: GPUConfig, snapshot: dict) -> Dict[str, Any]:
        """探针列表项"""
        return ProbeService._build_base(gpu, snapshot)

    @staticmethod
    def build_probe_detail(gpu: GPUConfig, snapshot: dict) -> Dict[str, Any]:
        """探针详情（含 assets）"""
        data = ProbeService._build_base(gpu, snapshot)
        data["assets"] = gpu.get_cached_assets() if hasattr(gpu, 'get_cached_assets') else {}
        return data

    @staticmethod
    def build_probes_list(gpus: List[GPUConfig], snapshot: dict) -> list:
        """批量构建探针列表"""
        return [ProbeService.build_probe_summary(g, snapshot) for g in gpus]

    # ── ComfyUI 生命周期 ──────────────────────────────────

    @staticmethod
    def _daemon_post(gpu: GPUConfig, endpoint: str, payload: dict, timeout: int = 10) -> dict:
        """向 Daemon 发送 HTTP POST"""
        body = json.dumps(payload)
        req = urllib.request.Request(
            f"{gpu.get_daemon_url()}/lport/api/{endpoint}",
            data=body.encode('utf-8'),
            headers={**sign_request(body.encode('utf-8')), 'Content-Type': 'application/json'},
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=timeout) as response:
            return json.loads(response.read())

    @staticmethod
    def start_comfyui(gpu: GPUConfig, startup_args: Optional[str] = None) -> dict:
        """通过 Daemon 启动 ComfyUI"""
        if startup_args is None:
            startup_args = gpu.get_startup_args()
        else:
            gpu.set_startup_args(startup_args)
        args_array = startup_args.split() if startup_args else []
        return ProbeService._daemon_post(gpu, 'comfyui/start', {'args': args_array})

    @staticmethod
    def stop_comfyui(gpu: GPUConfig, force: bool = False) -> dict:
        """通过 Daemon 停止 ComfyUI"""
        return ProbeService._daemon_post(gpu, 'comfyui/stop', {'force': force})
