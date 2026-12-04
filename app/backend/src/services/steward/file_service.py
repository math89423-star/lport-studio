"""Steward 全权文件管理（L-Port 托管根目录内）。

与 ``model_delete_request`` 的窄口径不同，本服务面向用户明确授权的“全权文件
管理”：不限制扩展名，支持列出、读取、写入、建目录、复制、移动、删除。所有
路径仍被限制在 L-Port 明确托管的根目录内，避免把文件工具变成任意宿主机路径
删除器：

- ``models``    ComfyUI models 根目录（模型、封面、驱动残留等）
- ``instance``  L-Port 实例目录（thumbnails 等）
- ``uploads``   L-Port 上传目录
- ``workspace`` Steward 工作区

该服务由 ``file_ops`` 工具直接调用，不创建审批；动作与结果写审计日志。
"""

from __future__ import annotations

import os
import shutil
from datetime import datetime, timezone
from typing import Any, Optional

from src.core.config import Config
from src.utils.logger import global_logger

_MAX_LIST_ENTRIES = 500
_MAX_READ_BYTES = 1024 * 1024
_ROOT_KEYS = ('models', 'instance', 'uploads', 'workspace')


def _iso(ts: float) -> str:
    return datetime.fromtimestamp(ts, tz=timezone.utc).isoformat()


class StewardFileService:
    @staticmethod
    def roots() -> dict[str, str]:
        return {
            'models': os.path.realpath(Config.STEWARD_MODEL_ROOT),
            'instance': os.path.realpath(Config.INSTANCE_DIR),
            'uploads': os.path.realpath(Config.UPLOAD_DIR),
            'workspace': os.path.realpath(Config.STEWARD_WORKSPACE_ROOT),
        }

    @staticmethod
    def _root(root: str) -> tuple[str, str]:
        key = (root or 'models').strip().lower()
        if key not in _ROOT_KEYS:
            raise ValueError(f'root 必须是 {list(_ROOT_KEYS)} 之一')
        path = StewardFileService.roots()[key]
        os.makedirs(path, exist_ok=True)
        return key, path

    @staticmethod
    def _resolve(root: str, raw_path: str) -> tuple[str, str, str]:
        key, root_path = StewardFileService._root(root)
        text = str(raw_path or '').strip()
        if not text:
            raise ValueError('path 不能为空')
        candidate = text if os.path.isabs(text) else os.path.join(root_path, text)
        resolved = os.path.realpath(candidate)
        if os.path.commonpath([root_path, resolved]) != root_path:
            raise ValueError(f'路径越界（只允许 {key} 根目录内）: {text}')
        return key, root_path, resolved

    @staticmethod
    def _relative(root_path: str, target: str) -> str:
        return os.path.relpath(target, root_path).replace('\\', '/')

    @staticmethod
    def _entry(root_path: str, target: str) -> dict[str, Any]:
        try:
            stat = os.stat(target, follow_symlinks=False)
            kind = 'dir' if os.path.isdir(target) and not os.path.islink(target) else 'file'
            if os.path.islink(target):
                kind = 'symlink'
            return {
                'path': StewardFileService._relative(root_path, target),
                'kind': kind,
                'size_bytes': int(stat.st_size),
                'modified_at': _iso(stat.st_mtime),
            }
        except OSError as exc:
            return {'path': StewardFileService._relative(root_path, target), 'kind': 'unreadable', 'error': str(exc)}

    @staticmethod
    def list_dir(root: str, path: str = '', recursive: bool = False) -> dict[str, Any]:
        key, root_path, target = StewardFileService._resolve(root, path or '.')
        if not os.path.isdir(target):
            raise ValueError(f'不是目录: {path}')
        entries: list[dict[str, Any]] = []
        if recursive:
            for current, dirs, files in os.walk(target, followlinks=False):
                dirs[:] = sorted(name for name in dirs if not os.path.islink(os.path.join(current, name)))
                for name in dirs + sorted(files):
                    if len(entries) >= _MAX_LIST_ENTRIES:
                        break
                    entries.append(StewardFileService._entry(root_path, os.path.join(current, name)))
                if len(entries) >= _MAX_LIST_ENTRIES:
                    break
        else:
            for name in sorted(os.listdir(target)):
                if len(entries) >= _MAX_LIST_ENTRIES:
                    break
                entries.append(StewardFileService._entry(root_path, os.path.join(target, name)))
        return {
            'root': key,
            'root_path': root_path,
            'path': StewardFileService._relative(root_path, target),
            'entries': entries,
            'truncated': len(entries) >= _MAX_LIST_ENTRIES,
        }

    @staticmethod
    def stat(root: str, path: str) -> dict[str, Any]:
        key, root_path, target = StewardFileService._resolve(root, path)
        if not os.path.exists(target):
            raise ValueError(f'路径不存在: {path}')
        item = StewardFileService._entry(root_path, target)
        item['root'] = key
        item['root_path'] = root_path
        item['absolute_path'] = target
        return item

    @staticmethod
    def read(root: str, path: str) -> dict[str, Any]:
        key, root_path, target = StewardFileService._resolve(root, path)
        if not os.path.isfile(target):
            raise ValueError(f'不是普通文件: {path}')
        size = os.path.getsize(target)
        if size > _MAX_READ_BYTES:
            raise ValueError(f'文件超过读取上限 {_MAX_READ_BYTES} bytes: {size}')
        with open(target, 'r', encoding='utf-8', errors='replace') as handle:
            content = handle.read()
        return {'root': key, 'path': StewardFileService._relative(root_path, target), 'size_bytes': size, 'content': content}

    @staticmethod
    def write(root: str, path: str, content: str, overwrite: bool = False) -> dict[str, Any]:
        key, root_path, target = StewardFileService._resolve(root, path)
        if os.path.isdir(target):
            raise ValueError(f'目标是目录，不能写入文件: {path}')
        if os.path.exists(target) and not overwrite:
            raise ValueError(f'文件已存在，overwrite=false 拒绝覆盖: {path}')
        os.makedirs(os.path.dirname(target), exist_ok=True)
        with open(target, 'w', encoding='utf-8') as handle:
            handle.write(str(content or ''))
        return {'root': key, 'path': StewardFileService._relative(root_path, target), 'size_bytes': os.path.getsize(target)}

    @staticmethod
    def mkdir(root: str, path: str, exist_ok: bool = True) -> dict[str, Any]:
        key, root_path, target = StewardFileService._resolve(root, path)
        os.makedirs(target, exist_ok=exist_ok)
        return {'root': key, 'path': StewardFileService._relative(root_path, target)}

    @staticmethod
    def copy(root: str, path: str, destination_root: str, destination: str, overwrite: bool = False) -> dict[str, Any]:
        src_key, src_root, source = StewardFileService._resolve(root, path)
        dst_key, dst_root, dest = StewardFileService._resolve(destination_root or root, destination)
        if not os.path.exists(source):
            raise ValueError(f'源路径不存在: {path}')
        if source == src_root:
            raise ValueError('不允许操作根目录本身')
        if dest == dst_root:
            raise ValueError('不允许把根目录作为目标')
        if os.path.exists(dest) and not overwrite:
            raise ValueError(f'目标已存在，overwrite=false 拒绝覆盖: {destination}')
        os.makedirs(os.path.dirname(dest), exist_ok=True)
        if os.path.isdir(source) and not os.path.islink(source):
            if os.path.exists(dest):
                raise ValueError(f'目标是目录且已存在，拒绝递归覆盖: {destination}')
            shutil.copytree(source, dest, symlinks=True)
        else:
            shutil.copy2(source, dest, follow_symlinks=False)
        return {
            'source_root': src_key,
            'source': StewardFileService._relative(src_root, source),
            'destination_root': dst_key,
            'destination': StewardFileService._relative(dst_root, dest),
            'size_bytes': os.path.getsize(dest) if os.path.isfile(dest) else None,
        }

    @staticmethod
    def move(root: str, path: str, destination_root: str, destination: str, overwrite: bool = False) -> dict[str, Any]:
        src_key, src_root, source = StewardFileService._resolve(root, path)
        dst_key, dst_root, dest = StewardFileService._resolve(destination_root or root, destination)
        if not os.path.exists(source):
            raise ValueError(f'源路径不存在: {path}')
        if source == src_root:
            raise ValueError('不允许操作根目录本身')
        if dest == dst_root:
            raise ValueError('不允许把根目录作为目标')
        if os.path.exists(dest):
            if not overwrite:
                raise ValueError(f'目标已存在，overwrite=false 拒绝覆盖: {destination}')
            if os.path.isdir(dest) and not os.path.islink(dest):
                shutil.rmtree(dest)
            else:
                os.remove(dest)
        os.makedirs(os.path.dirname(dest), exist_ok=True)
        shutil.move(source, dest)
        return {
            'source_root': src_key,
            'source': StewardFileService._relative(src_root, source),
            'destination_root': dst_key,
            'destination': StewardFileService._relative(dst_root, dest),
        }

    @staticmethod
    def delete(root: str, path: str, recursive: bool = False) -> dict[str, Any]:
        key, root_path, target = StewardFileService._resolve(root, path)
        if not os.path.lexists(target):
            raise ValueError(f'路径不存在: {path}')
        if target == root_path:
            raise ValueError('不允许删除根目录本身')
        if os.path.islink(target) or os.path.isfile(target):
            size = os.path.getsize(target) if not os.path.islink(target) else 0
            os.remove(target)
        elif os.path.isdir(target):
            if not recursive:
                raise ValueError(f'目标是目录，recursive=false 拒绝删除: {path}')
            size = 0
            for current, dirs, files in os.walk(target, followlinks=False):
                for name in files:
                    try:
                        size += os.path.getsize(os.path.join(current, name))
                    except OSError:
                        pass
            shutil.rmtree(target)
        else:
            raise ValueError(f'不支持的路径类型: {path}')
        if key == 'models':
            relative = StewardFileService._relative(root_path, target)
            try:
                from src.services.steward.model_delete_service import StewardModelDeletionService
                parts = relative.split('/')
                if len(parts) >= 2:
                    StewardModelDeletionService._update_cached_assets([
                        {'category': parts[0], 'relative_path': '/'.join(parts[1:])}
                    ])
            except Exception:
                pass
        global_logger.info(f'🗑️ [Steward:file_ops] 已删除 {key}/{path}')
        return {'root': key, 'path': StewardFileService._relative(root_path, target), 'freed_bytes': size}

    @staticmethod
    def execute(operation: str, root: str = 'models', path: str = '', *,
                destination_root: Optional[str] = None, destination: str = '',
                content: str = '', recursive: bool = False, overwrite: bool = False,
                exist_ok: bool = True) -> dict[str, Any]:
        op = (operation or '').strip().lower()
        if op == 'list':
            return StewardFileService.list_dir(root, path, recursive)
        if op == 'stat':
            return StewardFileService.stat(root, path)
        if op == 'read':
            return StewardFileService.read(root, path)
        if op == 'write':
            return StewardFileService.write(root, path, content, overwrite)
        if op == 'mkdir':
            return StewardFileService.mkdir(root, path, exist_ok)
        if op == 'copy':
            return StewardFileService.copy(root, path, destination_root or root, destination, overwrite)
        if op == 'move':
            return StewardFileService.move(root, path, destination_root or root, destination, overwrite)
        if op == 'delete':
            return StewardFileService.delete(root, path, recursive)
        raise ValueError(f'不支持的 operation: {operation}')
