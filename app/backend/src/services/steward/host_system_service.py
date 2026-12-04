"""Windows 宿主系统快照。

通过 node daemon 的 /system 读取 CPU、内存、GPU、磁盘、头部进程和两个本地
推理服务的状态。只读，不执行控制动作。
"""

from __future__ import annotations

import json
import urllib.error
import urllib.request
from typing import Any

from src.core.config import Config

SYSTEM_TIMEOUT_SECONDS = 30.0
USER_AGENT = 'L-Port-Steward/1.0'
NODE_CONTROL_TOKEN_HEADER = 'X-LPort-Token'


class StewardHostSystemService:
    @staticmethod
    def snapshot() -> dict[str, Any]:
        token = Config.STEWARD_NODE_CONTROL_TOKEN
        if not token:
            raise ValueError('后端未配置 LPORT_NODE_CONTROL_TOKEN，无法读取宿主系统快照')
        request = urllib.request.Request(
            f'{Config.STEWARD_NODE_CONTROL_URL}/system',
            headers={'User-Agent': USER_AGENT, NODE_CONTROL_TOKEN_HEADER: token},
            method='GET',
        )
        try:
            with urllib.request.urlopen(request, timeout=SYSTEM_TIMEOUT_SECONDS) as response:
                data = json.loads(response.read().decode('utf-8', errors='replace') or '{}')
        except urllib.error.HTTPError as exc:
            body = exc.read().decode('utf-8', errors='replace')[:240]
            raise ValueError(f'宿主系统快照返回 HTTP {exc.code}: {body or exc.reason}') from exc
        except urllib.error.URLError as exc:
            raise ValueError(f'宿主系统快照请求失败: {exc.reason}') from exc
        if not isinstance(data, dict):
            raise ValueError('宿主系统快照返回了非对象结果')
        if not data.get('ok'):
            raise ValueError(str(data.get('error') or '宿主系统快照失败'))
        return data
