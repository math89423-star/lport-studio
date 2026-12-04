"""Steward 长期记忆：@tr1v3r/dsh-ltm 的只读查询 + CLI 写入。

数据库由 DSH 进程与插件共享；读用 SQLite 只读连接，写走插件自带
`dsh-ltm` CLI，保证 FTS 索引、revision CAS 与去重逻辑不被绕过。
"""

from __future__ import annotations

import json
import os
import re
import sqlite3
import subprocess
import tempfile
import time
from pathlib import Path
from typing import Any

from src.core.config import Config

MEMORY_LIMIT_MAX = 500
MEMORY_TIMEOUT_S = 30
MEMORY_TEXT_MAX = 2000


class StewardMemoryError(Exception):
    def __init__(
        self,
        message: str,
        code: str = 'memory_failed',
        status: int = 400,
        current_revision: int | None = None,
    ):
        super().__init__(message)
        self.message = message
        self.code = code
        self.status = status
        self.current_revision = current_revision


class StewardMemoryService:
    @staticmethod
    def profile_root() -> Path:
        return Path(Config.STEWARD_DSH_HOME).expanduser() / 'profiles' / Config.STEWARD_DSH_PROFILE

    @staticmethod
    def db_path() -> Path:
        return Path(Config.STEWARD_DSH_HOME).expanduser() / 'memory' / 'ltm.db'

    @staticmethod
    def cli_path() -> Path:
        return StewardMemoryService.profile_root() / 'node_modules' / '.bin' / 'dsh-ltm'

    @staticmethod
    def enabled() -> bool:
        return StewardMemoryService.cli_path().is_file()

    @staticmethod
    def _user_kwargs() -> dict[str, Any]:
        if not hasattr(os, 'geteuid') or os.geteuid() != 0:
            return {}
        uid = Config.STEWARD_DSH_UID
        gid = Config.STEWARD_DSH_GID
        if uid <= 0:
            return {}
        try:
            import pwd

            pwd.getpwuid(uid)
        except Exception:
            return {}
        return {'user': uid, 'group': gid, 'extra_groups': []}

    @staticmethod
    def _env() -> dict[str, str]:
        home = str(Path(Config.STEWARD_DSH_HOME).expanduser().parent)
        return {
            'PATH': '/usr/local/bin:/usr/bin:/bin',
            'HOME': home,
            'LANG': 'C.UTF-8',
            'LC_ALL': 'C.UTF-8',
            'TZ': 'Asia/Shanghai',
        }

    @staticmethod
    def _ensure_owner(path: Path) -> None:
        if not hasattr(os, 'chown') or os.geteuid() != 0:
            return
        try:
            os.chown(path, Config.STEWARD_DSH_UID, Config.STEWARD_DSH_GID)
        except Exception:
            pass

    @staticmethod
    def _connect() -> sqlite3.Connection | None:
        db = StewardMemoryService.db_path()
        if not db.exists():
            return None
        conn = sqlite3.connect(f'file:{db}?mode=ro', uri=True, timeout=5)
        conn.row_factory = sqlite3.Row
        return conn

    @staticmethod
    def _rows(limit: int = 200) -> list[dict[str, Any]]:
        conn = StewardMemoryService._connect()
        if conn is None:
            return []
        try:
            rows = conn.execute(
                'SELECT id, text, tags, scope, pinned, created_at, updated_at, '
                'last_confirmed_at, revision FROM memories '
                'ORDER BY pinned DESC, updated_at DESC, id DESC LIMIT ?',
                (limit,),
            ).fetchall()
            return [dict(row) for row in rows]
        except sqlite3.OperationalError as exc:
            if 'no such table' in str(exc):
                return []
            raise
        finally:
            conn.close()

    @staticmethod
    def _counts() -> tuple[int, int]:
        conn = StewardMemoryService._connect()
        if conn is None:
            return 0, 0
        try:
            total = int(conn.execute('SELECT COUNT(*) FROM memories').fetchone()[0])
            pinned = int(conn.execute('SELECT COUNT(*) FROM memories WHERE pinned = 1').fetchone()[0])
            return total, pinned
        except sqlite3.OperationalError as exc:
            if 'no such table' in str(exc):
                return 0, 0
            raise
        finally:
            conn.close()

    @staticmethod
    def _get(memory_id: int) -> dict[str, Any] | None:
        conn = StewardMemoryService._connect()
        if conn is None:
            return None
        try:
            row = conn.execute(
                'SELECT id, text, tags, scope, pinned, created_at, updated_at, '
                'last_confirmed_at, revision FROM memories WHERE id = ?',
                (memory_id,),
            ).fetchone()
            return dict(row) if row is not None else None
        except sqlite3.OperationalError as exc:
            if 'no such table' in str(exc):
                return None
            raise
        finally:
            conn.close()

    @staticmethod
    def _cli(args: list[str], timeout: int = MEMORY_TIMEOUT_S) -> dict[str, Any]:
        cli = StewardMemoryService.cli_path()
        if not cli.is_file():
            raise StewardMemoryError('长期记忆插件未安装或 profile 不可用', 'memory_disabled', 503)
        cmd = [str(cli), '--db', str(StewardMemoryService.db_path()), '--json', *args]
        try:
            proc = subprocess.run(
                cmd,
                cwd=str(StewardMemoryService.profile_root()),
                env=StewardMemoryService._env(),
                stdin=subprocess.DEVNULL,
                capture_output=True,
                text=True,
                timeout=max(5, timeout),
                **StewardMemoryService._user_kwargs(),
            )
        except subprocess.TimeoutExpired as exc:
            raise StewardMemoryError('记忆库操作超时', 'memory_timeout', 504) from exc
        raw = (proc.stdout or '').strip()
        payload: dict[str, Any] = {}
        if raw:
            try:
                payload = json.loads(raw)
            except json.JSONDecodeError:
                payload = {}
        if proc.returncode != 0:
            err = payload.get('error') if isinstance(payload, dict) else None
            if isinstance(err, dict):
                code = str(err.get('code') or 'memory_failed')
                message = str(err.get('message') or code)
                current = err.get('currentRevision')
                if code == 'MEMORY_REVISION_CONFLICT':
                    raise StewardMemoryError(
                        '记忆已被 Agent 更新，请刷新后再改',
                        'memory_conflict',
                        409,
                        int(current) if current is not None else None,
                    )
                raise StewardMemoryError(message, code.lower(), 400)
            if isinstance(err, str) and err.strip():
                raise StewardMemoryError(err.strip(), 'memory_failed', 400)
            message = raw or (proc.stderr or '').strip() or f'dsh-ltm exited {proc.returncode}'
            raise StewardMemoryError(message[:400], 'memory_failed', 400)
        if not isinstance(payload, dict):
            raise StewardMemoryError('记忆库返回格式异常', 'memory_bad_payload', 502)
        return payload

    @staticmethod
    def _normalize_tags(value: Any) -> list[str]:
        if value is None:
            return []
        if isinstance(value, str):
            raw = value.split(',')
        elif isinstance(value, list):
            raw = [str(item) for item in value]
        else:
            raise StewardMemoryError('tags 必须是字符串或数组', 'bad_request', 400)
        return [re.sub(r'\s+', '-', item.strip().lower()) for item in raw if item.strip()]

    @staticmethod
    def _next_id() -> int:
        conn = StewardMemoryService._connect()
        if conn is None:
            return 1
        try:
            row = conn.execute('SELECT COALESCE(MAX(id), 0) + 1 AS next_id FROM memories').fetchone()
            return int(row['next_id'] if row is not None else 1)
        except sqlite3.OperationalError as exc:
            if 'no such table' in str(exc):
                return 1
            raise
        finally:
            conn.close()

    @staticmethod
    def list(limit: int = 200) -> dict[str, Any]:
        limit = max(1, min(int(limit), MEMORY_LIMIT_MAX))
        records = StewardMemoryService._rows(limit)
        total, pinned = StewardMemoryService._counts()
        return {
            'enabled': StewardMemoryService.enabled(),
            'db_exists': StewardMemoryService.db_path().exists(),
            'count': total,
            'pinned_count': pinned,
            'records': records,
        }

    @staticmethod
    def create(body: dict[str, Any]) -> dict[str, Any]:
        text = str(body.get('text') or '').strip()
        if not text:
            raise StewardMemoryError('记忆内容不能为空', 'bad_request', 400)
        if len(text) > MEMORY_TEXT_MAX:
            raise StewardMemoryError(f'记忆内容不能超过 {MEMORY_TEXT_MAX} 字', 'bad_request', 400)
        if not StewardMemoryService.enabled():
            raise StewardMemoryError('长期记忆插件未安装或 profile 不可用', 'memory_disabled', 503)
        tags = StewardMemoryService._normalize_tags(body.get('tags'))
        pinned = bool(body.get('pinned'))

        for _ in range(5):
            memory_id = StewardMemoryService._next_id()
            now_ms = int(time.time() * 1000)
            payload = {
                'format': 'dsh-ltm-export/2',
                'records': [{
                    'id': memory_id,
                    'text': text,
                    'tags': ' '.join(tags),
                    'scope': '',
                    'pinned': pinned,
                    'createdAt': now_ms,
                    'updatedAt': now_ms,
                    'lastConfirmedAt': now_ms,
                    'revision': 1,
                }],
            }
            fd, path = tempfile.mkstemp(prefix='lport-memory-', suffix='.json')
            os.close(fd)
            try:
                Path(path).write_text(json.dumps(payload, ensure_ascii=False), encoding='utf-8')
                os.chmod(path, 0o644)
                StewardMemoryService._cli(['import', path])
            except StewardMemoryError as exc:
                if 'conflicts with an existing record' in exc.message:
                    continue
                raise
            finally:
                try:
                    os.unlink(path)
                except OSError:
                    pass
            record = StewardMemoryService._get(memory_id)
            if record is not None:
                return record
            raise StewardMemoryError('记忆写入后不可见', 'memory_not_visible', 502)
        raise StewardMemoryError('记忆编号冲突，请重试', 'memory_conflict', 409)

    @staticmethod
    def update(memory_id: int, body: dict[str, Any]) -> dict[str, Any]:
        if not StewardMemoryService.enabled():
            raise StewardMemoryError('长期记忆插件未安装或 profile 不可用', 'memory_disabled', 503)
        current = StewardMemoryService._get(memory_id)
        if current is None:
            raise StewardMemoryError(f'记忆 #{memory_id} 不存在', 'not-found', 404)
        expected = body.get('expected_revision')
        if expected is not None:
            try:
                expected = int(expected)
            except (TypeError, ValueError) as exc:
                raise StewardMemoryError('expected_revision 必须是整数', 'bad_request', 400) from exc
            if expected != current['revision']:
                raise StewardMemoryError(
                    '记忆已被 Agent 更新，请刷新后再改',
                    'memory_conflict',
                    409,
                    current['revision'],
                )

        changed_text = body.get('text')
        changed_tags = body.get('tags') is not None
        changed_pinned = body.get('pinned') is not None
        if changed_text is not None:
            if not isinstance(changed_text, str) or not changed_text.strip():
                raise StewardMemoryError('记忆内容不能为空', 'bad_request', 400)
            if len(changed_text.strip()) > MEMORY_TEXT_MAX:
                raise StewardMemoryError(f'记忆内容不能超过 {MEMORY_TEXT_MAX} 字', 'bad_request', 400)
        if not changed_text and not changed_tags and not changed_pinned:
            raise StewardMemoryError('没有要保存的改动', 'bad_request', 400)

        revision = expected if expected is not None else current['revision']
        latest = current
        if changed_text is not None and changed_text.strip() != current['text']:
            args = ['edit', str(memory_id), '--text', changed_text.strip(), '--expected-revision', str(revision)]
            latest = StewardMemoryService._cli(args).get('record') or latest
            revision = latest.get('revision', revision + 1)
        if changed_tags:
            tags = StewardMemoryService._normalize_tags(body.get('tags'))
            if ' '.join(tags) != current['tags']:
                args = ['tag', str(memory_id), '--tags', ','.join(tags), '--expected-revision', str(revision)]
                latest = StewardMemoryService._cli(args).get('record') or latest
                revision = latest.get('revision', revision + 1)
        if changed_pinned:
            desired = bool(body.get('pinned'))
            if desired != bool(current['pinned']):
                args = ['pin', str(memory_id)]
                if not desired:
                    args.append('--off')
                args += ['--expected-revision', str(revision)]
                latest = StewardMemoryService._cli(args).get('record') or latest
                revision = latest.get('revision', revision + 1)

        final = StewardMemoryService._get(memory_id)
        if final is None:
            raise StewardMemoryError(f'记忆 #{memory_id} 保存后不可见', 'memory_not_visible', 502)
        return final

    @staticmethod
    def delete(memory_id: int, expected_revision: Any = None) -> dict[str, Any]:
        if not StewardMemoryService.enabled():
            raise StewardMemoryError('长期记忆插件未安装或 profile 不可用', 'memory_disabled', 503)
        current = StewardMemoryService._get(memory_id)
        if current is None:
            raise StewardMemoryError(f'记忆 #{memory_id} 不存在', 'not-found', 404)
        args = ['forget', str(memory_id)]
        if expected_revision is not None:
            try:
                args += ['--expected-revision', str(int(expected_revision))]
            except (TypeError, ValueError) as exc:
                raise StewardMemoryError('expected_revision 必须是整数', 'bad_request', 400) from exc
        StewardMemoryService._cli(args)
        return {'deleted': True, 'id': memory_id}
