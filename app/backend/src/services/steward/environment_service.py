"""Steward 环境体检与 GPU 配置变更。

体检只做只读探测：数据库、队列、模型挂载点、活跃 ComfyUI 节点。GPU 配置
变更属于写操作，必须由审批执行器调用 `apply_gpu_config`，工具本身不能直接改库。
"""

from __future__ import annotations

import json
import os
import shutil
import urllib.error
import urllib.request
from datetime import datetime, timezone
from typing import Any, Optional
from urllib.parse import urlparse

from sqlalchemy import text

from src.core.config import Config
from src.core.extensions import db
from src.models.config_model import GPUConfig, LLMConfig
from src.models.task_log import TaskLog
from src.services.cluster.gpu_config_service import GPUConfigService
from src.services.cluster.health_watchdog import GPUWatchdog
from src.utils.logger import global_logger


def _utc_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _probe_json(url: str, timeout: float = 4.0) -> tuple[bool, Any, Optional[str]]:
    try:
        req = urllib.request.Request(url, headers={'User-Agent': 'L-Port-Steward/1.0'})
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            if resp.status >= 400:
                return False, None, f'HTTP {resp.status}'
            return True, json.loads(resp.read().decode('utf-8', errors='replace')), None
    except urllib.error.HTTPError as exc:
        return False, None, f'HTTP {exc.code}'
    except Exception as exc:
        return False, None, str(exc)


class StewardEnvironmentService:
    @staticmethod
    def _check(name: str, status: str, detail: str, **extra: Any) -> dict[str, Any]:
        return {'name': name, 'status': status, 'detail': detail, **extra}

    @staticmethod
    def queue_snapshot() -> dict[str, Any]:
        from src.core.extensions import task_queue
        depth = task_queue.get_queue_depth() if task_queue else {}
        counts = {'queued': int(depth.get('queued', 0)), 'running': int(depth.get('running', 0))}
        try:
            failed = TaskLog.query.filter(
                TaskLog.is_deleted.is_(False),
                TaskLog.status == 'failed',
            ).order_by(TaskLog.created_at.desc()).limit(5).all()
            counts['recent_failed'] = [
                {
                    'id': task.id,
                    'type': task.task_type,
                    'error': (task.error_message or '')[:160],
                    'created_at': task.created_at.isoformat() + 'Z' if task.created_at else None,
                }
                for task in failed
            ]
            counts['failed_total'] = TaskLog.query.filter(
                TaskLog.is_deleted.is_(False), TaskLog.status == 'failed'
            ).count()
            counts['completed_total'] = TaskLog.query.filter(
                TaskLog.is_deleted.is_(False), TaskLog.status == 'completed'
            ).count()
        except Exception as exc:
            # 连接池中的旧连接可能已被 MySQL 端关闭；回滚后再让审计事务
            # 拿到干净 session，否则后续所有写审计都会被污染。
            try:
                db.session.rollback()
            except Exception:
                pass
            counts['recent_failed'] = []
            counts['error'] = str(exc)
        return counts

    @staticmethod
    def _probe_node(gpu: GPUConfig, snapshot: dict) -> dict[str, Any]:
        base = (gpu.url or '').rstrip('/')
        cached = snapshot.get(gpu.id, {}) if isinstance(snapshot, dict) else {}
        node = {
            'id': gpu.id,
            'name': gpu.name,
            'url': gpu.url,
            'engine_type': gpu.engine_type,
            'is_active': bool(gpu.is_active),
            'cached_status': cached.get('status', 'unknown'),
            'models_path': gpu.models_path,
            'custom_nodes_path': gpu.custom_nodes_path,
        }
        if not base or gpu.engine_type == 'cloud':
            node['comfyui'] = {'status': 'n/a', 'detail': '云端引擎或未配置本地地址'}
            return node
        ok, stats, error = _probe_json(f'{base}/system_stats')
        node['comfyui'] = {'status': 'ok' if ok else 'error', 'detail': '可达' if ok else (error or '不可达')}
        if ok and isinstance(stats, dict):
            devices = stats.get('devices') or []
            node['devices'] = [
                {'name': d.get('name'), 'vram_total': d.get('vram_total'), 'vram_free': d.get('vram_free')}
                for d in devices if isinstance(d, dict)
            ]
        q_ok, queue, q_err = _probe_json(f'{base}/queue')
        node['native_queue'] = {
            'status': 'ok' if q_ok else 'warn',
            'running': len(queue.get('queue_running', [])) if isinstance(queue, dict) else 0,
            'pending': len(queue.get('queue_pending', [])) if isinstance(queue, dict) else 0,
            'detail': '可达' if q_ok else (q_err or '原生队列不可读'),
        }
        return node

    @staticmethod
    def health() -> dict[str, Any]:
        snapshot = GPUWatchdog.get_snapshot()
        checks: list[dict[str, Any]] = []
        gpus: list[GPUConfig] = []
        db_ok = True

        # 数据库：先探活并 rollback，避免池中旧连接把后续审计事务带坏。
        last_db_error: Optional[str] = None
        for attempt in range(2):
            try:
                db.session.execute(text('SELECT 1'))
                last_db_error = None
                break
            except Exception as exc:
                last_db_error = str(exc)
                try:
                    db.session.rollback()
                except Exception:
                    pass
        if last_db_error:
            db_ok = False
            checks.append(StewardEnvironmentService._check('数据库', 'error', f'不可用: {last_db_error}'))
        else:
            checks.append(StewardEnvironmentService._check('数据库', 'ok', '连接正常'))
            try:
                gpus = GPUConfig.query.filter(GPUConfig.engine_type != 'cloud').all()
            except Exception as exc:
                db_ok = False
                try:
                    db.session.rollback()
                except Exception:
                    pass
                checks.append(StewardEnvironmentService._check('数据库', 'error', f'读取节点失败: {exc}'))

        nodes = [StewardEnvironmentService._probe_node(gpu, snapshot) for gpu in gpus]
        active_nodes = [n for n in nodes if n['is_active']]

        # ComfyUI
        if active_nodes:
            for node in active_nodes:
                status = node['comfyui']['status']
                checks.append(StewardEnvironmentService._check(
                    f'ComfyUI · {node["name"]}',
                    'ok' if status == 'ok' else 'error',
                    node['comfyui']['detail'],
                    gpu_id=node['id'],
                ))
        else:
            checks.append(StewardEnvironmentService._check('ComfyUI', 'warn', '没有启用的本地节点'))

        # 模型挂载点
        root = Config.STEWARD_MODEL_ROOT
        if os.path.isdir(root):
            usage = shutil.disk_usage(root)
            free_gb = round(usage.free / (1024 ** 3), 1)
            checks.append(StewardEnvironmentService._check(
                '模型目录', 'ok' if os.access(root, os.W_OK) else 'error',
                f'{root} · 剩余 {free_gb} GB',
                free_gb=free_gb,
                writable=os.access(root, os.W_OK),
            ))
        else:
            checks.append(StewardEnvironmentService._check(
                '模型目录', 'warn',
                f'{root} 不存在；模型下载暂不可用，需要先挂载 ComfyUI/models',
            ))

        # LLM
        if not db_ok:
            checks.append(StewardEnvironmentService._check('LLM', 'warn', '数据库不可用，跳过 LLM 配置检查'))
        else:
            try:
                llm = LLMConfig.query.filter_by(is_active=True).first()
                checks.append(StewardEnvironmentService._check(
                    'LLM', 'ok' if llm else 'warn',
                    f'活跃配置: {llm.name}' if llm else '没有启用的 LLM 配置',
                ))
            except Exception as exc:
                try:
                    db.session.rollback()
                except Exception:
                    pass
                checks.append(StewardEnvironmentService._check('LLM', 'warn', str(exc)))

        # 队列
        queue = StewardEnvironmentService.queue_snapshot()
        queue_status = 'warn' if queue.get('error') else 'ok'
        queue_detail = (
            f'排队 {queue.get("queued", 0)} / 执行中 {queue.get("running", 0)} / 失败累计 {queue.get("failed_total", 0)}'
        )
        if queue.get('error'):
            queue_detail += f' · 统计失败: {queue["error"]}'
        checks.append(StewardEnvironmentService._check('任务队列', queue_status, queue_detail))

        # 任一 error 则整体 error；否则有 warn 则 warn。
        overall = 'error' if any(c['status'] == 'error' for c in checks) else (
            'warn' if any(c['status'] == 'warn' for c in checks) else 'ok'
        )
        return {
            'status': overall,
            'checks': checks,
            'nodes': nodes,
            'queue': queue,
            'model_root': root,
            'generated_at': _utc_iso(),
        }

    @staticmethod
    def status_snapshot() -> dict[str, Any]:
        """左侧实例卡用的轻量快照，避免每次页面加载都探测全部节点。"""
        snapshot = GPUWatchdog.get_snapshot()
        nodes = []
        db_error = ''
        try:
            gpus = GPUConfig.query.filter(GPUConfig.engine_type != 'cloud').all()
        except Exception as exc:
            try:
                db.session.rollback()
            except Exception:
                pass
            db_error = str(exc)
            gpus = []
        for gpu in gpus:
            cached = snapshot.get(gpu.id, {}) if isinstance(snapshot, dict) else {}
            nodes.append({
                'id': gpu.id,
                'name': gpu.name,
                'url': gpu.url,
                'is_active': bool(gpu.is_active),
                'status': cached.get('status', 'unknown'),
                'models_path': gpu.models_path,
            })
        queue = StewardEnvironmentService.queue_snapshot()
        root = Config.STEWARD_MODEL_ROOT
        root_ok = os.path.isdir(root)
        return {
            'nodes': nodes,
            'queue': queue,
            'model_root': {'path': root, 'ok': root_ok, 'writable': os.access(root, os.W_OK) if root_ok else False},
            'generated_at': _utc_iso(),
            **({'db_error': db_error} if db_error else {}),
        }

    @staticmethod
    def validate_gpu_config_args(args: dict[str, Any]) -> dict[str, Any]:
        gpu_id = int(args.get('gpu_id') or 0)
        gpu = GPUConfigService.get_by_id(gpu_id)
        if not gpu:
            raise ValueError(f'GPU 节点 {gpu_id} 不存在')
        changed: dict[str, Any] = {}

        if args.get('url'):
            parsed = urlparse(str(args['url']).strip())
            if parsed.scheme not in {'http', 'https'} or not parsed.netloc:
                raise ValueError('url 必须是 http(s) 地址')
            changed['url'] = str(args['url']).strip().rstrip('/')

        for field in ('models_path', 'custom_nodes_path'):
            value = args.get(field)
            if value not in (None, ''):
                # 允许 Windows 盘符路径，但必须是绝对路径；拒绝相对路径和回退目录。
                if not (os.path.isabs(value) or (len(value) > 2 and value[1] == ':')):
                    raise ValueError(f'{field} 必须是绝对路径')
                if '..' in value.replace('\\', '/'):
                    raise ValueError(f'{field} 不允许包含 ..')
                changed[field] = value

        if not changed:
            raise ValueError('没有可变更的字段')
        return {'gpu_id': gpu_id, 'name': gpu.name, 'changed': changed}

    @staticmethod
    def apply_gpu_config(args: dict[str, Any]) -> dict[str, Any]:
        """审批通过后的 GPU 配置变更。白名单字段，不接受任意 JSON。"""
        checked = StewardEnvironmentService.validate_gpu_config_args(args)
        gpu = GPUConfigService.get_by_id(checked['gpu_id'])
        changed = checked['changed']
        for field, value in changed.items():
            setattr(gpu, field, value)
        db.session.commit()
        global_logger.info(f'✅ [Steward] GPU 配置已更新 id={checked["gpu_id"]}: {changed}')
        return {'gpu_id': checked['gpu_id'], 'name': checked['name'], 'changed': changed}
