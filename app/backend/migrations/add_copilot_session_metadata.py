"""
数据库迁移脚本：copilot_sessions 表新增 metadata JSON 列 (nullable)

用途：
- Pipeline 会话写入 {"source":"pipeline","pipeline_id":"..."}
- Creative 会话存量为 NULL, 不回填
- 未来可扩展其他来源标记

幂等安全：列已存在时跳过。
"""
import sqlite3
import os
import sys

if sys.platform == 'win32':
    import io
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')

sys.path.insert(0, os.path.dirname(__file__))
from _db_path import desktop_db_path  # noqa: E402

db_path = str(desktop_db_path())

try:
    conn = sqlite3.connect(db_path)
    cursor = conn.cursor()

    # 检查 copilot_sessions 表是否存在
    cursor.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='copilot_sessions'")
    if cursor.fetchone() is None:
        print("[SKIP] copilot_sessions 表不存在，跳过迁移")
        conn.close()
        sys.exit(0)

    # 检查列是否已存在
    cursor.execute("PRAGMA table_info('copilot_sessions')")
    columns = [row[1] for row in cursor.fetchall()]
    if 'source_meta' in columns:
        print("[SKIP] source_meta 列已存在，跳过迁移")
        conn.close()
        sys.exit(0)

    print("添加 source_meta 列到 copilot_sessions 表...")
    cursor.execute("ALTER TABLE copilot_sessions ADD COLUMN source_meta TEXT")
    conn.commit()
    print("[OK] 迁移成功！source_meta 列已添加（默认 NULL，存量不回填）")

    conn.close()
except Exception as e:
    print(f"[ERROR] 迁移失败: {e}")
    import traceback
    traceback.print_exc()
    sys.exit(1)
