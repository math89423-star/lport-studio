"""技能包安装 / 删除。

上传的 ZIP 先落到隔离的 upload 目录，只有审批通过后才解包进 profile。
所有路径都按 POSIX 归一化，拒绝绝对路径、`..`、symlink 和超限包。
"""

from __future__ import annotations

import os
import re
import shutil
import time
import uuid
import zipfile
from pathlib import Path, PurePosixPath
from typing import Any, BinaryIO

import yaml

from src.core.config import Config
from src.services.steward.plugin_service import StewardPluginService

MAX_UPLOAD_BYTES = 20 * 1024 * 1024
MAX_UNCOMPRESSED_BYTES = 40 * 1024 * 1024
MAX_FILES = 250
MAX_SKILL_NAME = 64
_SKILL_NAME = re.compile(r'^[a-z0-9][a-z0-9._-]*$')


class SkillPackageError(ValueError):
    pass


class SkillPackageService:
    @staticmethod
    def upload_root() -> Path:
        root = Path(Config.STEWARD_SKILL_UPLOAD_ROOT).expanduser()
        root.mkdir(parents=True, exist_ok=True)
        return root

    @staticmethod
    def upload_path(upload_id: str) -> Path:
        clean = (upload_id or '').strip()
        if not re.fullmatch(r'[0-9a-f]{32}', clean):
            raise SkillPackageError('上传标识无效')
        return SkillPackageService.upload_root() / f'{clean}.zip'

    @staticmethod
    def purge_stale_uploads(max_age_s: int = 24 * 3600) -> None:
        cutoff = time.time() - max_age_s
        for item in SkillPackageService.upload_root().glob('*.zip'):
            try:
                if item.stat().st_mtime < cutoff:
                    item.unlink(missing_ok=True)
            except OSError:
                continue

    @staticmethod
    def _parse_frontmatter(text: str) -> dict[str, Any]:
        if not text.startswith('---'):
            raise SkillPackageError('SKILL.md 缺少 YAML frontmatter')
        parts = text.split('---', 2)
        if len(parts) < 3:
            raise SkillPackageError('SKILL.md frontmatter 没有闭合')
        try:
            meta = yaml.safe_load(parts[1]) or {}
        except Exception as exc:
            raise SkillPackageError(f'SKILL.md frontmatter 无法解析: {exc}') from exc
        if not isinstance(meta, dict):
            raise SkillPackageError('SKILL.md frontmatter 必须是对象')
        return meta

    @staticmethod
    def _safe_member_name(raw: str) -> PurePosixPath:
        name = (raw or '').replace('\\', '/')
        path = PurePosixPath(name)
        if path.is_absolute() or any(part in ('', '.', '..') for part in path.parts):
            raise SkillPackageError(f'技能包包含非法路径: {raw}')
        return path

    @staticmethod
    def inspect_zip(path: Path) -> dict[str, Any]:
        try:
            archive = zipfile.ZipFile(path)
        except zipfile.BadZipFile as exc:
            raise SkillPackageError('不是有效的 ZIP 文件') from exc
        with archive:
            files: list[tuple[zipfile.ZipInfo, PurePosixPath]] = []
            total = 0
            for info in archive.infolist():
                if info.is_dir():
                    continue
                raw = info.filename
                if raw.startswith('__MACOSX/') or Path(raw).name == '.DS_Store':
                    continue
                if info.flag_bits & 0x1:
                    raise SkillPackageError('不支持加密 ZIP')
                mode = (info.external_attr >> 16) & 0o170000
                if mode == 0o120000:
                    raise SkillPackageError('技能包不能包含符号链接')
                rel = SkillPackageService._safe_member_name(raw)
                total += max(0, info.file_size)
                if total > MAX_UNCOMPRESSED_BYTES:
                    raise SkillPackageError('解压后体积超过 40 MB 限制')
                if len(files) >= MAX_FILES:
                    raise SkillPackageError(f'技能包文件数超过 {MAX_FILES} 个限制')
                files.append((info, rel))
            if not files:
                raise SkillPackageError('技能包为空')

            candidates = [(info, rel) for info, rel in files if rel.name == 'SKILL.md']
            if not candidates:
                raise SkillPackageError('技能包根目录缺少 SKILL.md')
            if len(candidates) > 1:
                raise SkillPackageError('技能包只能包含一个 SKILL.md')

            candidate_info, candidate_rel = candidates[0]
            tops = {rel.parts[0] for info, rel in files}
            if candidate_rel.parts == ('SKILL.md',):
                prefix = PurePosixPath('.')
                skill_md_info = candidate_info
            elif len(tops) == 1 and len(candidate_rel.parts) == 2:
                prefix = PurePosixPath(candidate_rel.parts[0])
                skill_md_info = candidate_info
            else:
                raise SkillPackageError('技能包需为根目录 SKILL.md，或单一顶层目录内的 SKILL.md')

            data = archive.read(skill_md_info)
            try:
                text = data.decode('utf-8')
            except UnicodeDecodeError as exc:
                raise SkillPackageError('SKILL.md 必须是 UTF-8') from exc
            meta = SkillPackageService._parse_frontmatter(text)
            name = str(meta.get('name') or '').strip()
            if not name:
                raise SkillPackageError('SKILL.md frontmatter 缺少 name')
            if len(name) > MAX_SKILL_NAME or not _SKILL_NAME.fullmatch(name):
                raise SkillPackageError('技能名必须是小写字母/数字/._-，且不超过 64 字符')
            if name in {'lport-steward-ops'}:
                raise SkillPackageError(f'{name} 是核心技能名，不能覆盖')
            if (StewardPluginService._skill_dir(True) / name).exists() or (
                StewardPluginService._skill_dir(False) / name
            ).exists():
                raise SkillPackageError(f'技能 {name} 已存在，请先删除旧版本')

            description = str(meta.get('description') or '').strip()
            return {
                'name': name,
                'description': description,
                'prefix': '' if str(prefix) == '.' else str(prefix),
                'file_count': len(files),
                'size_bytes': total,
                'filename': path.name,
                'files': [str(rel) for info, rel in files[:12]],
            }

    @staticmethod
    def save_upload(fileobj: BinaryIO, filename: str) -> dict[str, Any]:
        if not (filename or '').lower().endswith('.zip'):
            raise SkillPackageError('只接受 .zip 技能包')
        upload_id = uuid.uuid4().hex
        path = SkillPackageService.upload_path(upload_id)
        try:
            with open(path, 'wb') as out:
                shutil.copyfileobj(fileobj, out, 1024 * 1024)
            size = path.stat().st_size
            if size <= 0 or size > MAX_UPLOAD_BYTES:
                raise SkillPackageError(f'技能包大小必须在 1 字节到 {MAX_UPLOAD_BYTES // 1024 // 1024} MB 之间')
            info = SkillPackageService.inspect_zip(path)
            info['upload_id'] = upload_id
            info['upload_bytes'] = size
            return info
        except Exception:
            path.unlink(missing_ok=True)
            raise

    @staticmethod
    def _chown_tree(root: Path) -> None:
        if not hasattr(os, 'geteuid') or os.geteuid() != 0:
            return
        try:
            for item in root.rglob('*'):
                os.chown(item, Config.STEWARD_DSH_UID, Config.STEWARD_DSH_GID)
            os.chown(root, Config.STEWARD_DSH_UID, Config.STEWARD_DSH_GID)
            parent = root.parent
            os.chown(parent, Config.STEWARD_DSH_UID, Config.STEWARD_DSH_GID)
        except OSError:
            pass

    @staticmethod
    def install_upload(upload_id: str, expected_name: str = '') -> dict[str, Any]:
        path = SkillPackageService.upload_path(upload_id)
        if not path.is_file():
            raise SkillPackageError('上传的技能包不存在或已被清理')
        info = SkillPackageService.inspect_zip(path)
        if expected_name and info['name'] != expected_name:
            raise SkillPackageError(f'技能包名称 {info["name"]} 与审批名称 {expected_name} 不一致')

        target = StewardPluginService._skill_dir(True) / info['name']
        if target.exists() or (StewardPluginService._skill_dir(False) / info['name']).exists():
            raise SkillPackageError(f'技能 {info["name"]} 已存在')
        target.parent.mkdir(parents=True, exist_ok=True)
        temp = target.parent / f'.install-{uuid.uuid4().hex}'
        prefix = info['prefix']
        extracted = 0
        try:
            with zipfile.ZipFile(path) as archive:
                for zinfo in archive.infolist():
                    if zinfo.is_dir():
                        continue
                    raw = zinfo.filename
                    if raw.startswith('__MACOSX/') or Path(raw).name == '.DS_Store':
                        continue
                    rel = SkillPackageService._safe_member_name(raw)
                    if prefix:
                        if PurePosixPath(rel).parts[0] != prefix:
                            continue
                        rel = PurePosixPath(*rel.parts[1:])
                    if not rel.parts or rel.name in ('.', ''):
                        continue
                    dest = temp / Path(*rel.parts)
                    dest.parent.mkdir(parents=True, exist_ok=True)
                    with archive.open(zinfo) as src, open(dest, 'wb') as out:
                        while True:
                            chunk = src.read(512 * 1024)
                            if not chunk:
                                break
                            extracted += len(chunk)
                            if extracted > MAX_UNCOMPRESSED_BYTES:
                                raise SkillPackageError('解压后体积超过 40 MB 限制')
                            out.write(chunk)
                    os.chmod(dest, 0o644)
            if not (temp / 'SKILL.md').is_file():
                raise SkillPackageError('解包后缺少 SKILL.md')
            os.replace(temp, target)
            SkillPackageService._chown_tree(target)
        except Exception:
            shutil.rmtree(temp, ignore_errors=True)
            raise
        finally:
            path.unlink(missing_ok=True)

        return {
            'ok': True,
            'action': 'skill_install',
            'name': info['name'],
            'skills': StewardPluginService.skills(),
        }

    @staticmethod
    def delete_skill(name: str) -> dict[str, Any]:
        clean = StewardPluginService.validate_skill_name(name)
        source = None
        for enabled in (True, False):
            candidate = StewardPluginService._skill_dir(enabled) / clean
            if candidate.is_dir():
                source = candidate
                break
        if not source:
            raise SkillPackageError(f'技能 {clean} 不存在或已被删除')
        trash = StewardPluginService.profile_root() / 'skills-trash'
        trash.mkdir(parents=True, exist_ok=True)
        target = trash / f'{clean}-{int(time.time())}'
        os.replace(source, target)
        SkillPackageService._chown_tree(target)
        return {
            'ok': True,
            'action': 'skill_remove',
            'name': clean,
            'skills': StewardPluginService.skills(),
        }
