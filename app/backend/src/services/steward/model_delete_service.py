"""审批式模型文件删除。

安全边界：
- 只接受模型根目录下的相对路径，必须形如 ``category/filename``；
- 只允许已知模型权重扩展名，只删普通文件，拒绝目录、通配符和符号链接；
- 路径必须落在 ``STEWARD_MODEL_ROOT`` 内，禁止 ``..`` 和绝对路径；
- 执行时按审批时记录的大小/mtime 再校验，文件变化则拒绝；
- 先把文件原子移入同盘暂存区，全部移动成功后再 unlink，避免中途失败留下半删状态。
"""

from __future__ import annotations

import json
import os
from datetime import datetime, timezone
from typing import Any

from flask import has_app_context

from src.core.config import Config
from src.core.extensions import db
from src.models.config_model import GPUConfig
from src.utils.logger import global_logger

_MODEL_EXTENSIONS = {'.safetensors', '.ckpt', '.pt', '.pth', '.bin', '.onnx', '.sft', '.gguf'}
_MAX_DELETE_FILES = 20
_STAGING_DIR = '.lport-delete-staging'
_MAX_LIST_FILES = 200


def _format_iso(timestamp: float) -> str:
    return datetime.fromtimestamp(timestamp, tz=timezone.utc).isoformat()


class StewardModelDeletionService:
    @staticmethod
    def _root(require_writable: bool = True) -> str:
        root = os.path.realpath(Config.STEWARD_MODEL_ROOT)
        if not os.path.isdir(root):
            raise ValueError(f'模型目录不存在: {root}')
        if require_writable and not os.access(root, os.W_OK):
            raise ValueError(f'模型目录不可写: {root}')
        return root

    @staticmethod
    def _normalize_path(raw: Any) -> str:
        text = str(raw or '').strip().replace('\\', '/')
        if not text:
            raise ValueError('文件路径不能为空')
        if text.startswith('/') or text.startswith('.'):
            raise ValueError(f'只接受模型根目录下的相对路径: {text}')
        parts = text.split('/')
        if len(parts) < 2:
            raise ValueError(f'路径必须包含分类目录和文件名: {text}')
        if any(part in {'', '.', '..'} for part in parts):
            raise ValueError(f'路径包含非法片段: {text}')
        if any(part.startswith('.') for part in parts):
            raise ValueError(f'不允许删除隐藏文件或隐藏目录: {text}')
        if parts[0] == _STAGING_DIR or parts[0].startswith('.'):
            raise ValueError(f'不允许删除隐藏目录或暂存目录: {text}')
        if not parts[-1].lower().endswith(tuple(_MODEL_EXTENSIONS)):
            raise ValueError(f'只允许删除模型权重文件: {text}')
        return '/'.join(parts)

    @staticmethod
    def _resolve(root: str, relative_path: str) -> dict[str, Any]:
        normalized = StewardModelDeletionService._normalize_path(relative_path)
        parts = normalized.split('/')
        candidate = os.path.join(root, *parts)
        for index in range(1, len(parts) + 1):
            if os.path.islink(os.path.join(root, *parts[:index])):
                raise ValueError(f'拒绝删除符号链接路径: {normalized}')
        if not os.path.exists(candidate):
            raise ValueError(f'文件不存在: {normalized}')
        if not os.path.isfile(candidate):
            raise ValueError(f'只允许删除普通文件，拒绝目录: {normalized}')
        target = os.path.realpath(candidate)
        if os.path.commonpath([root, target]) != root:
            raise ValueError(f'文件路径越界: {normalized}')
        stat = os.stat(target, follow_symlinks=False)
        return {
            'path': normalized,
            'category': parts[0],
            'relative_path': '/'.join(parts[1:]),
            'size_bytes': int(stat.st_size),
            'mtime_ns': int(stat.st_mtime_ns),
            'modified_at': _format_iso(stat.st_mtime),
        }

    @staticmethod
    def validate(paths: Any) -> dict[str, Any]:
        if not isinstance(paths, list) or not paths:
            raise ValueError('paths 必须是非空数组')
        if len(paths) > _MAX_DELETE_FILES:
            raise ValueError(f'一次最多删除 {_MAX_DELETE_FILES} 个文件，请分批处理')
        normalized = [StewardModelDeletionService._normalize_path(item) for item in paths]
        if len(set(normalized)) != len(normalized):
            raise ValueError('paths 中存在重复文件')
        root = StewardModelDeletionService._root()
        items = [StewardModelDeletionService._resolve(root, item) for item in normalized]
        return {
            'root': root,
            'paths': normalized,
            'items': items,
            'count': len(items),
            'total_bytes': sum(item['size_bytes'] for item in items),
        }

    @staticmethod
    def list_files(category: str = '', query: str = '', limit: int = 50) -> dict[str, Any]:
        root = StewardModelDeletionService._root(require_writable=False)
        category = (category or '').strip()
        query = (query or '').strip().lower()
        limit = max(1, min(int(limit or 50), _MAX_LIST_FILES))
        items: list[dict[str, Any]] = []
        total = 0
        for current_root, dirs, files in os.walk(root, followlinks=False):
            dirs[:] = [
                name for name in dirs
                if not name.startswith('.') and not os.path.islink(os.path.join(current_root, name))
            ]
            for filename in files:
                if not filename.lower().endswith(tuple(_MODEL_EXTENSIONS)):
                    continue
                path = os.path.join(current_root, filename)
                relative = os.path.relpath(path, root).replace('\\', '/')
                if relative.startswith('.') or os.path.islink(path):
                    continue
                parts = relative.split('/')
                if len(parts) < 2:
                    continue
                if category and parts[0] != category:
                    continue
                if query and query not in relative.lower():
                    continue
                try:
                    stat = os.stat(path, follow_symlinks=False)
                except OSError as exc:
                    global_logger.warning(f'⚠️ [Steward] 模型文件读取失败 {relative}: {exc}')
                    continue
                total += 1
                if len(items) < limit:
                    items.append({
                        'path': relative,
                        'category': parts[0],
                        'size_bytes': int(stat.st_size),
                        'modified_at': _format_iso(stat.st_mtime),
                    })
        items.sort(key=lambda item: (item['category'], item['path']))
        return {
            'root': root,
            'total': total,
            'items': items,
            'truncated': total > len(items),
            'source': 'local_models_root',
        }

    @staticmethod
    def _update_cached_assets(items: list[dict[str, Any]]) -> bool:
        if not has_app_context():
            return False
        deleted_map: dict[str, set[str]] = {}
        for item in items:
            deleted_map.setdefault(item['category'], set()).add(item['relative_path'])
        try:
            changed = False
            for gpu in GPUConfig.query.all():
                assets = gpu.get_cached_assets()
                if not isinstance(assets, dict):
                    continue
                updated: dict[str, Any] = {}
                for category, entries in assets.items():
                    paths = deleted_map.get(category)
                    if not paths or not isinstance(entries, list):
                        updated[category] = entries
                        continue
                    kept = []
                    for entry in entries:
                        path = entry.get('path') if isinstance(entry, dict) else str(entry)
                        if path not in paths:
                            kept.append(entry)
                    updated[category] = kept
                    changed = True
                gpu.cached_assets = json.dumps(updated, ensure_ascii=False)
            if changed:
                db.session.commit()
            return True
        except Exception as exc:
            db.session.rollback()
            global_logger.warning(f'⚠️ [Steward] 删除后刷新资产缓存失败: {exc}', exc_info=True)
            return False

    @staticmethod
    def execute(args: dict[str, Any], approval_token: str) -> dict[str, Any]:
        checked = StewardModelDeletionService.validate(args.get('paths'))
        expected = {
            item['path']: item
            for item in (args.get('items') or [])
            if isinstance(item, dict) and item.get('path')
        }
        for item in checked['items']:
            snapshot = expected.get(item['path'])
            if not snapshot:
                raise ValueError(f'审批缺少文件快照: {item["path"]}')
            if int(snapshot.get('size_bytes') or -1) != item['size_bytes']:
                raise ValueError(f'文件大小在审批后发生变化，拒绝删除: {item["path"]}')
            if int(snapshot.get('mtime_ns') or -1) != item['mtime_ns']:
                raise ValueError(f'文件修改时间在审批后发生变化，拒绝删除: {item["path"]}')

        staging_root = os.path.join(checked['root'], _STAGING_DIR, approval_token)
        if os.path.exists(staging_root):
            raise ValueError(f'暂存目录已存在，拒绝覆盖: {staging_root}')
        os.makedirs(staging_root, exist_ok=False)
        moved: list[tuple[str, str]] = []
        try:
            for item in checked['items']:
                source = os.path.join(checked['root'], *item['path'].split('/'))
                staged = os.path.join(staging_root, *item['path'].split('/'))
                os.makedirs(os.path.dirname(staged), exist_ok=True)
                os.replace(source, staged)
                moved.append((source, staged))
        except Exception:
            for source, staged in reversed(moved):
                try:
                    if os.path.exists(staged) and not os.path.exists(source):
                        os.replace(staged, source)
                except OSError as exc:
                    global_logger.warning(f'⚠️ [Steward] 删除回滚失败 {staged}: {exc}', exc_info=True)
            raise

        failed: list[str] = []
        failed_paths: set[str] = set()
        for item in checked['items']:
            staged = os.path.join(staging_root, *item['path'].split('/'))
            try:
                os.remove(staged)
            except OSError as exc:
                failed.append(f'{item["path"]}: {exc}')
                failed_paths.add(item['path'])
        try:
            for current_root, dirs, files in os.walk(staging_root, topdown=False):
                if not dirs and not files:
                    os.rmdir(current_root)
            if os.path.isdir(staging_root) and not os.listdir(staging_root):
                os.rmdir(staging_root)
            parent = os.path.dirname(staging_root)
            if os.path.isdir(parent) and not os.listdir(parent):
                os.rmdir(parent)
        except OSError as exc:
            global_logger.warning(f'⚠️ [Steward] 清理删除暂存目录失败: {exc}', exc_info=True)

        cache_updated = StewardModelDeletionService._update_cached_assets(checked['items'])
        result = {
            'ok': not failed,
            'deleted_count': len(checked['items']) - len(failed),
            'requested_count': len(checked['items']),
            'freed_bytes': sum(item['size_bytes'] for item in checked['items'] if item['path'] not in failed_paths),
            'files': checked['paths'],
            'cache_updated': cache_updated,
        }
        if failed:
            result['failed'] = failed
            raise RuntimeError(f'部分文件删除失败: {"; ".join(failed)}')
        global_logger.info(f'✅ [Steward] 模型文件已删除 {len(checked["items"])} 个: {checked["paths"]}')
        return result
