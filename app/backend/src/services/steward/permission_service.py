"""Steward 执行权限设置。

两种模式：

- ``approval``：所有写工具先创建审批卡，用户批准后才执行；读工具不受影响。
- ``direct``：所有写工具直接执行；写操作仍写审计，但不再生成审批卡。

设置落盘到 ``instance/steward_permission.json``，由 Gunicorn 多 worker 共享；
写入使用临时文件 + ``os.replace``，避免读到半截 JSON。
"""

from __future__ import annotations

import json
import os
import tempfile
from datetime import datetime, timezone
from typing import Any

from src.core.config import Config
from src.utils.logger import global_logger

MODE_APPROVAL = 'approval'
MODE_DIRECT = 'direct'
VALID_MODES = (MODE_APPROVAL, MODE_DIRECT)
DEFAULT_MODE = MODE_DIRECT

_MODE_LABELS = {
    MODE_APPROVAL: '审批模式',
    MODE_DIRECT: '完全模式',
}
_SETTING_FILENAME = 'steward_permission.json'


class StewardPermissionService:
    @staticmethod
    def _path() -> str:
        return os.path.join(Config.INSTANCE_DIR, _SETTING_FILENAME)

    @staticmethod
    def _read_file() -> dict[str, Any]:
        path = StewardPermissionService._path()
        try:
            with open(path, 'r', encoding='utf-8') as handle:
                payload = json.load(handle)
            if isinstance(payload, dict):
                return payload
        except FileNotFoundError:
            pass
        except (OSError, ValueError) as exc:
            global_logger.warning(f'⚠️ [Steward:permission] 读取设置失败，使用默认: {exc}')
        return {}

    @staticmethod
    def get_mode() -> str:
        mode = str(StewardPermissionService._read_file().get('mode') or '').strip().lower()
        return mode if mode in VALID_MODES else DEFAULT_MODE

    @staticmethod
    def is_direct() -> bool:
        return StewardPermissionService.get_mode() == MODE_DIRECT

    @staticmethod
    def get_state() -> dict[str, Any]:
        raw = StewardPermissionService._read_file()
        mode = str(raw.get('mode') or '').strip().lower()
        if mode not in VALID_MODES:
            mode = DEFAULT_MODE
        return {
            'mode': mode,
            'label': _MODE_LABELS[mode],
            'updated_at': raw.get('updated_at'),
            'updated_by': raw.get('updated_by') or 'default',
            'modes': [
                {
                    'mode': MODE_APPROVAL,
                    'label': _MODE_LABELS[MODE_APPROVAL],
                    'description': '写操作先创建审批卡，批准后执行。',
                },
                {
                    'mode': MODE_DIRECT,
                    'label': _MODE_LABELS[MODE_DIRECT],
                    'description': '写操作直接执行，不再生成审批卡。',
                },
            ],
        }

    @staticmethod
    def set_mode(mode: str, *, updated_by: str = 'ui') -> dict[str, Any]:
        clean = str(mode or '').strip().lower()
        if clean not in VALID_MODES:
            raise ValueError(f'mode 必须是 {list(VALID_MODES)} 之一')
        path = StewardPermissionService._path()
        directory = os.path.dirname(path)
        os.makedirs(directory, exist_ok=True)
        payload = {
            'mode': clean,
            'updated_at': datetime.now(timezone.utc).isoformat(),
            'updated_by': str(updated_by or 'ui')[:80],
        }
        fd, temp_path = tempfile.mkstemp(prefix='.steward_permission_', suffix='.tmp', dir=directory)
        try:
            with os.fdopen(fd, 'w', encoding='utf-8') as handle:
                json.dump(payload, handle, ensure_ascii=False, indent=2)
                handle.flush()
                os.fsync(handle.fileno())
            os.replace(temp_path, path)
            try:
                os.chmod(path, 0o644)
            except OSError:
                pass
        except Exception:
            try:
                os.unlink(temp_path)
            except OSError:
                pass
            raise
        global_logger.info(f'🔐 [Steward:permission] 执行权限切换为 {clean}（{updated_by}）')
        return StewardPermissionService.get_state()
