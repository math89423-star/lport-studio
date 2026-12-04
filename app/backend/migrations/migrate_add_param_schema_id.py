"""
数据库迁移脚本：添加 param_schema_id 列
"""
import sqlite3
import os
import sys

sys.path.insert(0, os.path.dirname(__file__))
from _db_path import desktop_db_path  # noqa: E402

db_path = str(desktop_db_path())

try:
    conn = sqlite3.connect(db_path)
    cursor = conn.cursor()

    # 检查列是否已存在
    cursor.execute("PRAGMA table_info(workflow_templates)")
    columns = [row[1] for row in cursor.fetchall()]

    if 'param_schema_id' not in columns:
        print("添加 param_schema_id 列...")
        cursor.execute("ALTER TABLE workflow_templates ADD COLUMN param_schema_id INTEGER")
        conn.commit()
        print("✅ 迁移成功！")
    else:
        print("⚠️ param_schema_id 列已存在，跳过迁移")

    conn.close()
except Exception as e:
    print(f"❌ 迁移失败: {e}")
