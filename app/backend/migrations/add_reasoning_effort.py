"""
数据库迁移脚本：llm_config 表新增 reasoning_effort 列

背景：
opencode 网关推理模型（/responses 端点族）支持 effort 五档
（minimal/low/medium/high/xhigh），跟 LLM 配置走。

本迁移只加列，不设默认值（null=不指定，走网关默认）。
线上 MySQL 库由同名逻辑单独执行（见汇报备份记录）。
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

    # 检查 llm_config 表是否存在
    cursor.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='llm_config'")
    if cursor.fetchone() is None:
        print("[SKIP] llm_config 表不存在，跳过迁移")
        conn.close()
        sys.exit(0)

    # 检查列是否已存在
    cursor.execute("PRAGMA table_info('llm_config')")
    columns = [row[1] for row in cursor.fetchall()]
    if 'reasoning_effort' in columns:
        print("[SKIP] reasoning_effort 列已存在，跳过迁移")
        conn.close()
        sys.exit(0)

    print("添加 reasoning_effort 列到 llm_config 表...")
    cursor.execute("ALTER TABLE llm_config ADD COLUMN reasoning_effort VARCHAR(16)")
    conn.commit()
    print("[OK] 迁移成功！reasoning_effort 列已添加（默认 NULL=不指定）")

    conn.close()
except Exception as e:
    print(f"[ERROR] 迁移失败: {e}")
    import traceback
    traceback.print_exc()
