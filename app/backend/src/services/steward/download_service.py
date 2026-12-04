"""审批式模型下载。

安全边界：
- 只允许 HuggingFace / ModelScope 的可信域名（含 HF CDN 重定向域名）；
- 只允许写入已存在的 ComfyUI models 子目录，拒绝路径穿越；
- 先落 ``.part``，校验 Content-Length / 可选 sha256 后原子替换；网络中断时按 Range 续传；
- 已有文件不覆盖，超过体积上限或磁盘余量不足直接失败。
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import threading
import time
import uuid
from datetime import datetime, timezone
from typing import Any, Optional
from urllib.parse import urlparse

import requests
from flask import current_app

from src.core.config import Config
from src.core.extensions import db
from src.models.steward import StewardApproval, StewardJob
from src.utils.logger import global_logger


_ALLOWED_HOSTS = {
    'huggingface.co',
    'www.huggingface.co',
    'cdn-lfs.huggingface.co',
    'cdn-lfs-us-1.hf.co',
    'cdn-lfs-eu-1.hf.co',
    'cas-bridge.xethub.hf.co',
    'us.aws.cdn.hf.co',
    'eu.aws.cdn.hf.co',
    'modelscope.cn',
    'www.modelscope.cn',
    'cdn.modelscope.cn',
}
# HuggingFace 的 CDN 会按区域切换子域（例如 us.aws.cdn.hf.co）；
# 这些子域仍由 HuggingFace 控制，允许其受控后缀，但不放宽到任意域名。
_ALLOWED_HOST_SUFFIXES = ('.cdn.hf.co',)
_CATEGORY_RE = re.compile(r'^[a-z0-9][a-z0-9_-]{0,63}$')
_FILENAME_RE = re.compile(r'^[A-Za-z0-9][A-Za-z0-9._+\-]{0,180}$')
_CHUNK = 1024 * 1024
_DOWNLOAD_ATTEMPTS = 5
_RETRY_BACKOFF_MAX = 10


def _host_allowed(host: str) -> bool:
    host = (host or '').lower()
    return host in _ALLOWED_HOSTS or any(host.endswith(suffix) for suffix in _ALLOWED_HOST_SUFFIXES)


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _json_load(raw: Optional[str]) -> dict:
    try:
        return json.loads(raw) if raw else {}
    except (TypeError, ValueError):
        return {}


class StewardDownloadService:
    @staticmethod
    def _validate_url(url: str) -> str:
        parsed = urlparse((url or '').strip())
        if parsed.scheme != 'https' or not parsed.netloc:
            raise ValueError('下载 URL 必须是 https 地址')
        if parsed.username or parsed.password:
            raise ValueError('下载 URL 不允许携带用户名/密码')
        host = (parsed.hostname or '').lower()
        if not _host_allowed(host):
            raise ValueError(f'不允许的下载域名: {host}')
        if parsed.port not in (None, 443):
            raise ValueError('下载 URL 只允许 443 端口')
        return parsed.geturl()

    @staticmethod
    def validate(args: dict[str, Any]) -> dict[str, Any]:
        url = StewardDownloadService._validate_url(str(args.get('url') or ''))
        category = (args.get('category') or '').strip().lower()
        filename = (args.get('filename') or '').strip()
        if not _CATEGORY_RE.match(category):
            raise ValueError('category 必须是已存在的 ComfyUI models 子目录名')
        if not _FILENAME_RE.match(filename) or filename in {'.', '..'}:
            raise ValueError('filename 不合法，不能包含路径分隔符或 ..')

        root = os.path.realpath(Config.STEWARD_MODEL_ROOT)
        if not os.path.isdir(root):
            raise ValueError(f'模型目录不存在: {root}，请先挂载 ComfyUI/models')
        category_dir = os.path.realpath(os.path.join(root, category))
        if os.path.commonpath([root, category_dir]) != root:
            raise ValueError('目标路径越界')
        if not os.path.isdir(category_dir):
            raise ValueError(f'模型分类目录不存在: {category}')
        target = os.path.realpath(os.path.join(category_dir, filename))
        if os.path.commonpath([category_dir, target]) != category_dir:
            raise ValueError('文件路径越界')
        if os.path.exists(target):
            raise ValueError(f'目标文件已存在，拒绝覆盖: {filename}')

        max_bytes = int(Config.STEWARD_MAX_DOWNLOAD_BYTES)
        expected_size = int(args.get('size_bytes') or 0)
        if expected_size < 0 or expected_size > max_bytes:
            raise ValueError('size_bytes 超出允许范围')
        free = shutil.disk_usage(root).free
        if free < max_bytes * 0.15 and expected_size and free < expected_size + 1024 ** 3:
            raise ValueError('磁盘余量不足')

        return {
            'url': url,
            'category': category,
            'filename': filename,
            'target_path': target,
            'expected_size': expected_size,
            'expected_sha256': (args.get('expected_sha256') or '').strip().lower(),
            'root': root,
            'free_bytes': free,
        }

    @staticmethod
    def create_job(approval: StewardApproval, args: dict[str, Any]) -> dict[str, Any]:
        checked = StewardDownloadService.validate(args)
        existing = StewardJob.query.filter_by(approval_token=approval.token).first()
        if existing:
            return existing.to_dict()
        job = StewardJob(
            id=f'stewardjob_{uuid.uuid4().hex[:16]}',
            approval_token=approval.token,
            kind='model_download',
            status='queued',
            payload_json=json.dumps(checked, ensure_ascii=False),
            progress_json=json.dumps({'bytes': 0, 'total': checked['expected_size'], 'percent': 0}),
        )
        db.session.add(job)
        db.session.commit()
        app = current_app._get_current_object()
        thread = threading.Thread(
            target=StewardDownloadService._run,
            args=(job.id, app),
            daemon=True,
            name=f'steward-download-{job.id}',
        )
        thread.start()
        return job.to_dict()

    @staticmethod
    def _update(job_id: str, *, status: Optional[str] = None, progress: Optional[dict] = None,
                result: Optional[dict] = None, error: Optional[str] = None) -> None:
        job = db.session.get(StewardJob, job_id)
        if not job:
            return
        if status:
            job.status = status
        if progress is not None:
            job.progress_json = json.dumps(progress, ensure_ascii=False)
        if result is not None:
            job.result_json = json.dumps(result, ensure_ascii=False)
        if error is not None:
            job.error_message = error[:2000]
        job.updated_at = _now()
        db.session.commit()

    @staticmethod
    def _run(job_id: str, app) -> None:
        with app.app_context():
            job = db.session.get(StewardJob, job_id)
            if not job:
                return
            payload = _json_load(job.payload_json)
            target = payload.get('target_path')
            part = f'{target}.part.{job_id[-8:]}'
            try:
                StewardDownloadService._update(job_id, status='running', error='')
                url = payload['url']
                max_bytes = int(Config.STEWARD_MAX_DOWNLOAD_BYTES)
                expected_size = int(payload.get('expected_size') or 0)
                expected_sha = payload.get('expected_sha256') or ''
                total = expected_size
                received = os.path.getsize(part) if os.path.exists(part) else 0
                if expected_size and received > expected_size:
                    os.remove(part)
                    received = 0

                for attempt in range(1, _DOWNLOAD_ATTEMPTS + 1):
                    headers = {'User-Agent': 'L-Port-Steward/1.0'}
                    if received:
                        headers['Range'] = f'bytes={received}-'
                    try:
                        with requests.get(
                            url,
                            stream=True,
                            timeout=(15, 180),
                            allow_redirects=True,
                            headers=headers,
                        ) as resp:
                            if resp.status_code == 416:
                                if expected_size and received == expected_size:
                                    break
                                raise RuntimeError(f'断点续传范围无效 HTTP 416 (已下载 {received} bytes)')
                            if received and resp.status_code == 206:
                                mode = 'ab'
                            elif resp.status_code == 200:
                                if received:
                                    global_logger.warning(
                                        f'[Steward] CDN 未按 Range 返回 206，重新从头下载: {payload["filename"]}'
                                    )
                                    received = 0
                                mode = 'wb'
                            else:
                                raise RuntimeError(f'下载失败 HTTP {resp.status_code}')
                            # 重定向后的最终域名必须仍在白名单内。
                            final_host = (urlparse(resp.url).hostname or '').lower()
                            if not _host_allowed(final_host):
                                raise RuntimeError(f'重定向到了不允许的域名: {final_host}')

                            content_range = resp.headers.get('Content-Range') or ''
                            range_total = re.search(r'/(\d+)$', content_range)
                            if range_total:
                                total = int(range_total.group(1))
                            elif resp.status_code == 206:
                                length = resp.headers.get('Content-Length')
                                if length:
                                    total = received + int(length)
                            else:
                                length = resp.headers.get('Content-Length')
                                if length:
                                    total = int(length)
                            if not total:
                                total = expected_size
                            if total > max_bytes:
                                raise RuntimeError(f'文件超过体积上限: {total} bytes')
                            free = shutil.disk_usage(os.path.dirname(target)).free
                            if total and free < total + 512 * 1024 * 1024:
                                raise RuntimeError('磁盘余量不足（需要保留 512MB 安全余量）')

                            os.makedirs(os.path.dirname(part), exist_ok=True)
                            last_emit = time.monotonic()
                            with open(part, mode) as handle:
                                for chunk in resp.iter_content(chunk_size=_CHUNK):
                                    if not chunk:
                                        continue
                                    handle.write(chunk)
                                    received += len(chunk)
                                    if received > max_bytes:
                                        raise RuntimeError(f'文件超过体积上限: {received} bytes')
                                    if time.monotonic() - last_emit >= 1.0:
                                        percent = int(received * 100 / total) if total else 0
                                        StewardDownloadService._update(
                                            job_id,
                                            progress={'bytes': received, 'total': total, 'percent': min(percent, 99)},
                                        )
                                        last_emit = time.monotonic()

                            # 有些 CDN 会静默截断连接而不抛异常，这里主动补一次续传。
                            if expected_size and received < expected_size:
                                raise requests.exceptions.ChunkedEncodingError(
                                    f'连接提前结束: {received}/{expected_size}'
                                )
                            if not expected_size and total and received < total:
                                raise requests.exceptions.ChunkedEncodingError(
                                    f'连接提前结束: {received}/{total}'
                                )
                            break
                    except (requests.exceptions.RequestException, OSError) as exc:
                        if attempt >= _DOWNLOAD_ATTEMPTS:
                            raise RuntimeError(f'下载中断，已重试 {_DOWNLOAD_ATTEMPTS} 次（已保留 {received} bytes）: {exc}')
                        global_logger.warning(
                            f'[Steward] 下载中断，准备续传 {payload["filename"]} '
                            f'({received} bytes, attempt {attempt}/{_DOWNLOAD_ATTEMPTS}): {exc}'
                        )
                        time.sleep(min(attempt * 2, _RETRY_BACKOFF_MAX))

                if expected_size and received != expected_size:
                    raise RuntimeError(f'文件大小不符: got {received}, expected {expected_size}')
                sha256 = hashlib.sha256()
                with open(part, 'rb') as handle:
                    for chunk in iter(lambda: handle.read(_CHUNK), b''):
                        sha256.update(chunk)
                digest = sha256.hexdigest()
                if expected_sha and digest != expected_sha:
                    raise RuntimeError(f'sha256 校验失败: got {digest}')
                if os.path.exists(target):
                    raise RuntimeError('目标文件在下载期间出现，拒绝覆盖')
                os.replace(part, target)
                StewardDownloadService._update(
                    job_id,
                    status='completed',
                    progress={'bytes': received, 'total': received, 'percent': 100},
                    result={
                        'path': target,
                        'bytes': received,
                        'sha256': digest,
                        'category': payload['category'],
                        'filename': payload['filename'],
                    },
                )
                global_logger.info(f'✅ [Steward] 模型下载完成: {target} ({received} bytes)')
            except Exception as exc:
                # 保留 .part，下一次同一 job 重试可以直接 Range 续传。
                StewardDownloadService._update(job_id, status='failed', error=str(exc))
                global_logger.error(f'❌ [Steward] 模型下载失败 {job_id}: {exc}', exc_info=True)

    @staticmethod
    def get_job(job_id: str) -> Optional[dict[str, Any]]:
        job = db.session.get(StewardJob, job_id)
        return job.to_dict() if job else None

    @staticmethod
    def list_jobs(limit: int = 20) -> list[dict[str, Any]]:
        rows = StewardJob.query.order_by(StewardJob.created_at.desc()).limit(max(1, min(limit, 100))).all()
        return [row.to_dict() for row in rows]
