"""ComfyUI 节点显存与生命周期动作。

Steward 工具只负责创建审批；真正的网络动作由审批执行器调用这里。所有
动作先读取原生队列与显存，队列有任务时默认拒绝，除非用户明确要求 force。
启停由 Windows 宿主侧的 node daemon 执行；容器无法直接创建宿主进程。
"""

from __future__ import annotations

import json
import time
import urllib.error
import urllib.request
from typing import Any, Literal, Optional

from src.core.config import Config
from src.models.config_model import GPUConfig
from src.utils.logger import global_logger

ComfyAction = Literal['free_vram', 'restart', 'start', 'stop']

VALID_ACTIONS: tuple[ComfyAction, ...] = ('free_vram', 'restart', 'start', 'stop')
ACTION_LABELS: dict[str, str] = {
    'free_vram': '释放显存',
    'restart': '重启节点',
    'start': '启动节点',
    'stop': '关闭节点',
}
PROBE_TIMEOUT_SECONDS = 6.0
ACTION_TIMEOUT_SECONDS = 15.0
DAEMON_STOP_TIMEOUT_SECONDS = 30.0
VRAM_SETTLE_SECONDS = 1.0
BYTES_PER_GB = 1024 ** 3
GB_DECIMALS = 2
USER_AGENT = 'L-Port-Steward/1.0'
NODE_CONTROL_TOKEN_HEADER = 'X-LPort-Token'


class StewardComfyControlService:
    @staticmethod
    def find_node(gpu_id: Optional[int] = None) -> GPUConfig:
        query = GPUConfig.query.filter(GPUConfig.engine_type != 'cloud')
        if gpu_id is not None:
            query = query.filter(GPUConfig.id == gpu_id)
        else:
            query = query.filter(GPUConfig.is_active.is_(True))
        node = query.first()
        if not node:
            raise ValueError('找不到可用的本地 ComfyUI 节点')
        if not (node.url or '').strip():
            raise ValueError(f'节点「{node.name}」没有配置服务地址')
        return node

    @staticmethod
    def _request_json(
        url: str,
        *,
        method: str = 'GET',
        payload: Optional[dict[str, Any]] = None,
        timeout: float = PROBE_TIMEOUT_SECONDS,
        headers: Optional[dict[str, str]] = None,
    ) -> Any:
        data = None
        request_headers = {'User-Agent': USER_AGENT, **(headers or {})}
        if payload is not None:
            data = json.dumps(payload, ensure_ascii=False).encode('utf-8')
            request_headers['Content-Type'] = 'application/json'
        request = urllib.request.Request(url, data=data, headers=request_headers, method=method)
        try:
            with urllib.request.urlopen(request, timeout=timeout) as response:
                raw = response.read().decode('utf-8', errors='replace')
                return json.loads(raw) if raw.strip() else {}
        except urllib.error.HTTPError as exc:
            body = exc.read().decode('utf-8', errors='replace')[:240]
            raise ValueError(f'ComfyUI 返回 HTTP {exc.code}: {body or exc.reason}') from exc
        except urllib.error.URLError as exc:
            raise ValueError(f'ComfyUI 请求失败: {exc.reason}') from exc

    @staticmethod
    def _base_url(node: GPUConfig) -> str:
        return (node.url or '').rstrip('/')

    @staticmethod
    def snapshot(node: GPUConfig) -> dict[str, Any]:
        base = StewardComfyControlService._base_url(node)
        try:
            stats = StewardComfyControlService._request_json(f'{base}/system_stats')
            queue = StewardComfyControlService._request_json(f'{base}/queue')
        except Exception as exc:
            raise ValueError(f'节点「{node.name}」不可达：{exc}') from exc

        devices = stats.get('devices') if isinstance(stats, dict) else []
        device = devices[0] if isinstance(devices, list) and devices else {}
        vram_total = int(device.get('vram_total') or 0)
        vram_free = int(device.get('vram_free') or 0)
        running = queue.get('queue_running') if isinstance(queue, dict) else []
        pending = queue.get('queue_pending') if isinstance(queue, dict) else []
        return {
            'vram_total': vram_total,
            'vram_free': vram_free,
            'vram_total_gb': round(vram_total / BYTES_PER_GB, GB_DECIMALS),
            'vram_free_gb': round(vram_free / BYTES_PER_GB, GB_DECIMALS),
            'queue_running': len(running or []),
            'queue_pending': len(pending or []),
        }

    @staticmethod
    def _daemon_request(action: str) -> dict[str, Any]:
        base = Config.STEWARD_NODE_CONTROL_URL
        token = Config.STEWARD_NODE_CONTROL_TOKEN
        if not token:
            raise ValueError('后端未配置 LPORT_NODE_CONTROL_TOKEN，无法调用宿主节点守护进程')
        timeout = (
            float(Config.STEWARD_NODE_START_TIMEOUT_S)
            if action in ('start', 'restart')
            else DAEMON_STOP_TIMEOUT_SECONDS
        )
        try:
            result = StewardComfyControlService._request_json(
                f'{base}/control',
                method='POST',
                payload={'action': action},
                timeout=timeout,
                headers={NODE_CONTROL_TOKEN_HEADER: token},
            )
        except ValueError as exc:
            raise ValueError(f'宿主节点守护进程不可用：{exc}') from exc
        if not isinstance(result, dict):
            raise ValueError('宿主节点守护进程返回了非对象结果')
        if not result.get('ok'):
            raise ValueError(
                str(result.get('error') or result.get('message') or '宿主节点守护进程拒绝了请求')
            )
        return result

    @staticmethod
    def _safe_snapshot(node: GPUConfig) -> dict[str, Any]:
        try:
            return StewardComfyControlService.snapshot(node)
        except ValueError:
            return {}

    @staticmethod
    def prepare(
        gpu_id: Optional[int],
        action: str,
        force: bool = False,
    ) -> tuple[GPUConfig, dict[str, Any]]:
        if action not in VALID_ACTIONS:
            raise ValueError(f'不支持的节点动作: {action}')
        node = StewardComfyControlService.find_node(gpu_id)

        if action == 'start':
            before = StewardComfyControlService._safe_snapshot(node)
            if before:
                raise ValueError(f'节点「{node.name}」已经在运行，无需启动')
            return node, {}

        snapshot = StewardComfyControlService.snapshot(node)
        if not force and (snapshot['queue_running'] or snapshot['queue_pending']):
            raise ValueError(
                f'节点「{node.name}」还有 {snapshot["queue_running"]} 个执行中 / '
                f'{snapshot["queue_pending"]} 个排队任务；先等队列清空，'
                '或由用户明确确认中断后再传 force=true。'
            )
        return node, snapshot

    @staticmethod
    def _daemon_lifecycle(node: GPUConfig, action: str, force: bool) -> dict[str, Any]:
        try:
            result = StewardComfyControlService._daemon_request(action)
        except ValueError as exc:
            if action == 'start':
                raise ValueError(f'启动失败：{exc}') from exc
            return StewardComfyControlService._legacy_lifecycle(node, action, force, exc)

        if action == 'stop':
            after = {'online': False, 'status': result.get('status')}
            message = f'已通过宿主守护进程关闭「{node.name}」，节点已离线。'
        else:
            after = StewardComfyControlService._safe_snapshot(node)
            if after:
                message = (
                    f'已通过宿主守护进程启动「{node.name}」。'
                    if action == 'start'
                    else f'已通过宿主守护进程重启「{node.name}」。'
                )
            else:
                after = {'online': False, 'status': result.get('status')}
                message = (
                    f'宿主守护进程报告「{node.name}」状态为 '
                    f'{result.get("status") or "unknown"}，但节点端口尚未就绪。'
                )
        return {
            'after': after,
            'message': message,
            'daemon': {
                'status': result.get('status'),
                'pid': result.get('pid'),
                'pids': result.get('pids'),
            },
            'fallback': False,
        }

    @staticmethod
    def _legacy_lifecycle(
        node: GPUConfig,
        action: str,
        force: bool,
        daemon_error: Exception,
    ) -> dict[str, Any]:
        base = StewardComfyControlService._base_url(node)
        if action == 'stop':
            StewardComfyControlService._request_json(
                f'{base}/lport/api/shutdown',
                method='POST',
                payload={'force': force},
                timeout=ACTION_TIMEOUT_SECONDS,
            )
            message = (
                f'宿主守护进程不可用（{daemon_error}），已回退到节点内置停机路由；'
                f'「{node.name}」会离线，需要宿主守护进程恢复后才能启动。'
            )
            after = {'online': False}
        else:
            StewardComfyControlService._request_json(
                f'{base}/lport/api/reboot',
                method='POST',
                payload={},
                timeout=ACTION_TIMEOUT_SECONDS,
            )
            message = f'宿主守护进程不可用（{daemon_error}），已回退到节点内置重启路由。'
            after = {}
        return {
            'after': after,
            'message': message,
            'daemon': None,
            'fallback': True,
            'daemon_error': str(daemon_error),
        }

    @staticmethod
    def execute(gpu_id: Optional[int], action: str, force: bool = False) -> dict[str, Any]:
        node, before = StewardComfyControlService.prepare(gpu_id, action, force)
        base = StewardComfyControlService._base_url(node)
        label = ACTION_LABELS[action]

        if action == 'free_vram':
            StewardComfyControlService._request_json(
                f'{base}/free',
                method='POST',
                payload={'unload_models': True, 'free_memory': True},
                timeout=ACTION_TIMEOUT_SECONDS,
            )
            time.sleep(VRAM_SETTLE_SECONDS)
            after = StewardComfyControlService.snapshot(node)
            message = (
                f'已让「{node.name}」卸载模型并清理显存缓存；'
                f'空闲显存 {before["vram_free_gb"]} GB → {after["vram_free_gb"]} GB。'
            )
            lifecycle: dict[str, Any] = {'after': after, 'message': message, 'daemon': None, 'fallback': False}
        else:
            lifecycle = StewardComfyControlService._daemon_lifecycle(node, action, force)

        global_logger.info(f'✅ [Steward] ComfyUI 节点动作: {label} · {node.name}')
        return {
            'ok': True,
            'action': action,
            'action_label': label,
            'gpu_id': node.id,
            'gpu_name': node.name,
            'before': before,
            **lifecycle,
            'force': force,
        }
