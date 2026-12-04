# backend/app/services/production/a2a_store.py
"""A2A 生产工单的持久账本。

为什么用 SQLite 而不是进程内 dict：
- gunicorn 有 4 个 worker，quote / execute / status 可能落在不同进程；
- 审批 token 的 nonce 必须跨进程唯一，防止同一张批文被两个 worker 重复执行；
- 任务账本需要唯一索引 + CAS 更新，JSON 文件在并发下容易丢写。

表只存工单控制面，不存图片字节；图片仍由 TaskLog / 输出目录管理。
"""
from __future__ import annotations

import json
import os
import sqlite3
import threading
import time

from src.core.config import Config

DB_PATH = os.path.join(Config.BASE_DIR, "instance", "a2a_jobs.db")
_LOCK = threading.RLock()


def _now() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


def _connect():
    os.makedirs(os.path.dirname(DB_PATH), exist_ok=True)
    conn = sqlite3.connect(DB_PATH, timeout=30)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA synchronous=NORMAL")
    return conn


def init_db():
    with _LOCK:
        conn = _connect()
        try:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS a2a_jobs (
                    job_id TEXT PRIMARY KEY,
                    quote_id TEXT NOT NULL,
                    plan_id TEXT NOT NULL,
                    plan_revision TEXT NOT NULL DEFAULT '',
                    brief_hash TEXT NOT NULL,
                    status TEXT NOT NULL DEFAULT 'quoted',
                    feasibility TEXT NOT NULL DEFAULT 'ready',
                    template_id TEXT NOT NULL DEFAULT '',
                    engine TEXT NOT NULL DEFAULT '',
                    route TEXT NOT NULL DEFAULT 'local',
                    capacity_json TEXT NOT NULL DEFAULT '{}',
                    quote_json TEXT NOT NULL DEFAULT '{}',
                    brief_json TEXT NOT NULL DEFAULT '{}',
                    params_json TEXT NOT NULL DEFAULT '{}',
                    task_id TEXT NOT NULL DEFAULT '',
                    approval_nonce TEXT NOT NULL DEFAULT '',
                    idempotency_key TEXT NOT NULL DEFAULT '',
                    error TEXT NOT NULL DEFAULT '',
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );
                CREATE UNIQUE INDEX IF NOT EXISTS idx_a2a_nonce
                    ON a2a_jobs(approval_nonce) WHERE approval_nonce <> '';
                CREATE UNIQUE INDEX IF NOT EXISTS idx_a2a_idem
                    ON a2a_jobs(idempotency_key) WHERE idempotency_key <> '';
                CREATE INDEX IF NOT EXISTS idx_a2a_plan
                    ON a2a_jobs(plan_id, created_at DESC);
                CREATE TABLE IF NOT EXISTS a2a_events (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    job_id TEXT NOT NULL,
                    event_type TEXT NOT NULL,
                    payload_json TEXT NOT NULL DEFAULT '{}',
                    created_at TEXT NOT NULL,
                    seq INTEGER NOT NULL DEFAULT 0
                );
                CREATE INDEX IF NOT EXISTS idx_a2a_events_job
                    ON a2a_events(job_id, id);
                """
            )
            conn.commit()
        finally:
            conn.close()


def _row_to_dict(row):
    if row is None:
        return None
    out = dict(row)
    for key in ("capacity_json", "quote_json", "brief_json", "params_json"):
        try:
            out[key.replace("_json", "")] = json.loads(out.get(key) or "{}")
        except Exception:
            out[key.replace("_json", "")] = {}
    return out


def create_job(*, job_id, quote_id, plan_id, plan_revision, brief_hash, status,
               feasibility, template_id, engine, route, capacity, quote, brief, params):
    now = _now()
    with _LOCK:
        conn = _connect()
        try:
            conn.execute(
                """INSERT INTO a2a_jobs
                   (job_id, quote_id, plan_id, plan_revision, brief_hash, status,
                    feasibility, template_id, engine, route, capacity_json,
                    quote_json, brief_json, params_json, created_at, updated_at)
                   VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                (job_id, quote_id, plan_id, str(plan_revision), brief_hash, status,
                 feasibility, template_id, engine, route,
                 json.dumps(capacity, ensure_ascii=False),
                 json.dumps(quote, ensure_ascii=False),
                 json.dumps(brief, ensure_ascii=False),
                 json.dumps(params, ensure_ascii=False),
                 now, now),
            )
            conn.commit()
            return get_job(job_id)
        finally:
            conn.close()


def get_job(job_id):
    with _LOCK:
        conn = _connect()
        try:
            row = conn.execute("SELECT * FROM a2a_jobs WHERE job_id=?", (job_id,)).fetchone()
            return _row_to_dict(row)
        finally:
            conn.close()


def find_by_idempotency(key):
    if not key:
        return None
    with _LOCK:
        conn = _connect()
        try:
            row = conn.execute("SELECT * FROM a2a_jobs WHERE idempotency_key=?", (key,)).fetchone()
            return _row_to_dict(row)
        finally:
            conn.close()


def find_by_nonce(nonce):
    if not nonce:
        return None
    with _LOCK:
        conn = _connect()
        try:
            row = conn.execute("SELECT * FROM a2a_jobs WHERE approval_nonce=?", (nonce,)).fetchone()
            return _row_to_dict(row)
        finally:
            conn.close()


def update_job(job_id, **fields):
    if not fields:
        return get_job(job_id)
    allowed = {
        "status", "feasibility", "capacity_json", "quote_json", "params_json",
        "task_id", "approval_nonce", "idempotency_key", "error", "engine", "route",
        "template_id", "brief_hash", "plan_revision",
    }
    clean = {}
    for key, value in fields.items():
        if key not in allowed:
            continue
        clean[key] = json.dumps(value, ensure_ascii=False) if key.endswith("_json") else value
    clean["updated_at"] = _now()
    cols = ",".join("%s=?" % k for k in clean)
    with _LOCK:
        conn = _connect()
        try:
            cur = conn.execute("UPDATE a2a_jobs SET %s WHERE job_id=?" % cols,
                               list(clean.values()) + [job_id])
            conn.commit()
            if cur.rowcount == 0:
                return None
            return get_job(job_id)
        finally:
            conn.close()


def cas_status(job_id, expected, **fields):
    """仅当 status 仍为 expected 时更新；返回是否抢到。"""
    clean = {}
    for key, value in fields.items():
        if key in ("status", "feasibility", "task_id", "approval_nonce", "idempotency_key",
                   "error", "capacity_json", "quote_json", "params_json"):
            clean[key] = json.dumps(value, ensure_ascii=False) if key.endswith("_json") else value
    clean["updated_at"] = _now()
    cols = ",".join("%s=?" % k for k in clean)
    with _LOCK:
        conn = _connect()
        try:
            cur = conn.execute(
                "UPDATE a2a_jobs SET %s WHERE job_id=? AND status=?" % cols,
                list(clean.values()) + [job_id, expected],
            )
            conn.commit()
            return cur.rowcount == 1
        finally:
            conn.close()


def append_event(job_id, event_type, payload=None):
    now = _now()
    with _LOCK:
        conn = _connect()
        try:
            seq = conn.execute(
                "SELECT COALESCE(MAX(seq),0)+1 FROM a2a_events WHERE job_id=?", (job_id,)
            ).fetchone()[0]
            conn.execute(
                "INSERT INTO a2a_events(job_id,event_type,payload_json,created_at,seq) VALUES (?,?,?,?,?)",
                (job_id, event_type, json.dumps(payload or {}, ensure_ascii=False), now, seq),
            )
            conn.commit()
        finally:
            conn.close()


def list_events(job_id, limit=100):
    with _LOCK:
        conn = _connect()
        try:
            rows = conn.execute(
                "SELECT * FROM a2a_events WHERE job_id=? ORDER BY id ASC LIMIT ?",
                (job_id, max(1, min(int(limit or 100), 500))),
            ).fetchall()
            out = []
            for row in rows:
                item = dict(row)
                try:
                    item["payload"] = json.loads(item.pop("payload_json") or "{}")
                except Exception:
                    item["payload"] = {}
                out.append(item)
            return out
        finally:
            conn.close()


init_db()
