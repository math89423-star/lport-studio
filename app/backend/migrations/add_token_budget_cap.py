"""
数据库迁移脚本：llm_config 表新增 token_budget_cap 列

背景：
旧的 max_tokens=2000 是 to_dict() 硬编码的幻影值，从未落库。
现拆分为两个语义：
- requested_max_tokens：插件根据任务需求传值（如 intent_blueprint=6400）
- token_budget_cap：用户在 LLM 配置中设置的云端预算上限（防烧钱）

本迁移只加列，不设默认值（null=不设上限）。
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
    if 'token_budget_cap' in columns:
        print("[SKIP] token_budget_cap 列已存在，跳过迁移")
        conn.close()
        sys.exit(0)

    print("添加 token_budget_cap 列到 llm_config 表...")
    cursor.execute("ALTER TABLE llm_config ADD COLUMN token_budget_cap INTEGER")
    conn.commit()
    print("[OK] 迁移成功！token_budget_cap 列已添加（默认 NULL=不设上限）")

    conn.close()
except Exception as e:
    print(f"[ERROR] 迁移失败: {e}")
    import traceback
    traceback.print_exc()
