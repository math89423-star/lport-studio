"""
数据库迁移脚本：新增 Phase A 静态审查三张表

  - static_review_sessions
  - review_proposal_records
  - review_lint_failures

所有表均使用 CREATE TABLE IF NOT EXISTS，幂等安全。
"""

import sqlite3
import os
import sys

if sys.platform == "win32":
    import io
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8")

sys.path.insert(0, os.path.dirname(__file__))
from _db_path import desktop_db_path

db_path = str(desktop_db_path())

SQL = """
CREATE TABLE IF NOT EXISTS static_review_sessions (
    id TEXT PRIMARY KEY,
    run_id TEXT NOT NULL,
    pack_hash TEXT NOT NULL,
    pack_snapshot TEXT NOT NULL,
    reviewer_llm_config_id TEXT,
    raw_llm_output TEXT,
    status TEXT NOT NULL DEFAULT 'pack_built',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_srs_run_id ON static_review_sessions(run_id);
CREATE INDEX IF NOT EXISTS idx_srs_pack_hash ON static_review_sessions(pack_hash);

CREATE TABLE IF NOT EXISTS review_proposal_records (
    id TEXT PRIMARY KEY,
    session_id TEXT NOT NULL,
    finding TEXT NOT NULL,
    proposal TEXT NOT NULL,
    decision TEXT NOT NULL DEFAULT 'pending',
    human_edited_ops TEXT,
    decided_by TEXT,
    decided_at TEXT,
    applied_run_id TEXT,
    created_at TEXT NOT NULL,
    FOREIGN KEY (session_id) REFERENCES static_review_sessions(id)
);

CREATE INDEX IF NOT EXISTS idx_rpr_session_id ON review_proposal_records(session_id);

CREATE TABLE IF NOT EXISTS review_lint_failures (
    id TEXT PRIMARY KEY,
    session_id TEXT NOT NULL,
    raw_llm_output TEXT NOT NULL,
    failed_rules TEXT NOT NULL,
    created_at TEXT NOT NULL,
    FOREIGN KEY (session_id) REFERENCES static_review_sessions(id)
);

CREATE INDEX IF NOT EXISTS idx_rlf_session_id ON review_lint_failures(session_id);
"""

try:
    conn = sqlite3.connect(db_path)
    cursor = conn.cursor()

    # 检查 static_review_sessions 表是否已存在
    cursor.execute(
        "SELECT name FROM sqlite_master WHERE type='table' AND name='static_review_sessions'"
    )
    if cursor.fetchone() is not None:
        print("[SKIP] static_review_sessions 表已存在，跳过迁移")
        conn.close()
        sys.exit(0)

    print("创建 Phase A 静态审查三张表...")
    cursor.executescript(SQL)
    conn.commit()
    print("[OK] 迁移成功！已创建 static_review_sessions / review_proposal_records / review_lint_failures 三张表")

    conn.close()
except Exception as e:
    print(f"[ERROR] 迁移失败: {e}")
    import traceback
    traceback.print_exc()
    sys.exit(1)
