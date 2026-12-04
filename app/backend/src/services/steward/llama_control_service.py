"""llama.cpp 本地服务生命周期。

与 ComfyUI 不同，llama.cpp 没有原生队列/显存卸载接口；动作只做进程级
start / stop / restart，并通过宿主 node daemon 执行。默认端口 8081，避开
L-Port 前端占用的 8080。
"""

from __future__ import annotations

import json
import urllib.error
import urllib.request
from typing import Any, Literal, Optional

from src.core.config import Config
from src.utils.logger import global_logger

LlamaAction = Literal['restart', 'start', 'stop']

LLAMA_SERVICE_NAME = 'llama.cpp·Qwen3.5-9B'
LLAMA_MODEL_FILE = 'Qwen3.5-9B-abliterated-Q8_0.gguf'
VALID_ACTIONS: tuple[LlamaAction, ...] = ('restart', 'start', 'stop')
ACTION_LABELS: dict[str, str] = {
    'restart': '重启服务',
    'start': '启动服务',
    'stop': '关闭服务',
}
PROBE_TIMEOUT_SECONDS = 6.0
ACTION_TIMEOUT_SECONDS = 15.0
DAEMON_STOP_TIMEOUT_SECONDS = 30.0
USER_AGENT = 'L-Port-Steward/1.0'
NODE_CONTROL_TOKEN_HEADER = 'X-LPort-Token'


class StewardLlamaControlService:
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
            raise ValueError(f'llama.cpp 返回 HTTP {exc.code}: {body or exc.reason}') from exc
        except urllib.error.URLError as exc:
            raise ValueError(f'llama.cpp 请求失败: {exc.reason}') from exc

    @staticmethod
    def _base_url() -> str:
        return Config.STEWARD_LLAMA_URL.rstrip('/')

    @staticmethod
    def snapshot() -> dict[str, Any]:
        try:
            health = StewardLlamaControlService._request_json(
                f'{StewardLlamaControlService._base_url()}/health'
            )
        except Exception as exc:
            raise ValueError(f'服务「{LLAMA_SERVICE_NAME}」不可达：{exc}') from exc
        if not isinstance(health, dict):
            raise ValueError(f'服务「{LLAMA_SERVICE_NAME}」健康检查返回非对象')
        return {
            'online': True,
            'status': str(health.get('status') or 'ok'),
            'model': LLAMA_MODEL_FILE,
        }

    @staticmethod
    def _safe_snapshot() -> dict[str, Any]:
        try:
            return StewardLlamaControlService.snapshot()
        except ValueError:
            return {}

    @staticmethod
    def _daemon_request(action: str) -> dict[str, Any]:
        base = Config.STEWARD_NODE_CONTROL_URL
        token = Config.STEWARD_NODE_CONTROL_TOKEN
        if not token:
            raise ValueError('后端未配置 LPORT_NODE_CONTROL_TOKEN，无法调用宿主节点守护进程')
        timeout = (
            float(Config.STEWARD_LLAMA_START_TIMEOUT_S)
            if action in ('start', 'restart')
            else DAEMON_STOP_TIMEOUT_SECONDS
        )
        try:
            result = StewardLlamaControlService._request_json(
                f'{base}/control',
                method='POST',
                payload={'service': 'llama', 'action': action},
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
    def prepare(action: str) -> dict[str, Any]:
        if action not in VALID_ACTIONS:
            raise ValueError(f'不支持的 llama.cpp 动作: {action}')
        if action == 'start':
            before = StewardLlamaControlService._safe_snapshot()
            if before:
                raise ValueError(f'服务「{LLAMA_SERVICE_NAME}」已经在运行，无需启动')
            return {}
        return StewardLlamaControlService.snapshot()

    @staticmethod
    def execute(action: str) -> dict[str, Any]:
        before = StewardLlamaControlService.prepare(action)
        result = StewardLlamaControlService._daemon_request(action)

        if action == 'stop':
            after = {'online': False, 'status': result.get('status')}
            message = f'已通过宿主守护进程关闭「{LLAMA_SERVICE_NAME}」。'
        else:
            after = StewardLlamaControlService._safe_snapshot()
            if after:
                message = (
                    f'已通过宿主守护进程启动「{LLAMA_SERVICE_NAME}」，端口 '
                    f'{result.get("port") or Config.STEWARD_LLAMA_URL} 已就绪。'
                    if action == 'start' else
                    f'已通过宿主守护进程重启「{LLAMA_SERVICE_NAME}」。'
                )
            else:
                after = {'online': False, 'status': result.get('status')}
                message = (
                    f'宿主守护进程报告「{LLAMA_SERVICE_NAME}」状态为 '
                    f'{result.get("status") or "unknown"}，但健康检查尚未就绪。'
                )

        label = ACTION_LABELS[action]
        global_logger.info(f'✅ [Steward] llama.cpp 动作: {label}')
        return {
            'ok': True,
            'action': action,
            'action_label': label,
            'service': 'llama',
            'service_label': LLAMA_SERVICE_NAME,
            'before': before,
            'after': after,
            'daemon': {
                'status': result.get('status'),
                'pid': result.get('pid'),
                'pids': result.get('pids'),
                'port': result.get('port'),
            },
            'message': message,
        }
