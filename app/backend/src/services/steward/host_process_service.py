"""宿主进程停止动作。

只接受精确 PID + 预期进程名，由宿主 node daemon 二次校验后执行；不提供
按进程名模糊匹配或批量 kill。系统关键进程在 daemon 侧有硬编码保护名单。
"""

from __future__ import annotations

import json
import urllib.error
import urllib.request
from typing import Any

from src.core.config import Config

PROCESS_CONTROL_TIMEOUT_SECONDS = 20.0
USER_AGENT = 'L-Port-Steward/1.0'
NODE_CONTROL_TOKEN_HEADER = 'X-LPort-Token'


class StewardHostProcessControlService:
    @staticmethod
    def _request(payload: dict[str, Any], timeout: float = PROCESS_CONTROL_TIMEOUT_SECONDS) -> dict[str, Any]:
        token = Config.STEWARD_NODE_CONTROL_TOKEN
        if not token:
            raise ValueError('后端未配置 LPORT_NODE_CONTROL_TOKEN，无法调用宿主节点守护进程')
        request = urllib.request.Request(
            f'{Config.STEWARD_NODE_CONTROL_URL}/process/stop',
            data=json.dumps(payload, ensure_ascii=False).encode('utf-8'),
            headers={
                'User-Agent': USER_AGENT,
                'Content-Type': 'application/json',
                NODE_CONTROL_TOKEN_HEADER: token,
            },
            method='POST',
        )
        try:
            with urllib.request.urlopen(request, timeout=timeout) as response:
                data = json.loads(response.read().decode('utf-8', errors='replace') or '{}')
        except urllib.error.HTTPError as exc:
            body = exc.read().decode('utf-8', errors='replace')[:240]
            raise ValueError(f'宿主进程控制返回 HTTP {exc.code}: {body or exc.reason}') from exc
        except urllib.error.URLError as exc:
            raise ValueError(f'宿主进程控制请求失败: {exc.reason}') from exc
        if not isinstance(data, dict):
            raise ValueError('宿主进程控制返回了非对象结果')
        if not data.get('ok'):
            raise ValueError(str(data.get('error') or data.get('message') or '宿主守护进程拒绝了停止请求'))
        return data

    @staticmethod
    def stop(pid: int, expected_name: str, reason: str = '') -> dict[str, Any]:
        return StewardHostProcessControlService._request({
            'pid': int(pid),
            'name': str(expected_name or '').strip(),
            'reason': str(reason or '')[:300],
        })
