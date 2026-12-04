"""
数据库迁移脚本：重命名 cloud_image_configs 表为 gpt_image_configs

背景：
早期将 gpt-image 云端模型命名为 cloud_image，为了后续兼容其他云端模型
（如 Gemini、Flux 等），需要将具体的 GPT 图像适配器重命名为 gpt_image。
"""
import sqlite3
import os
import sys

# 设置输出编码为 UTF-8
if sys.platform == 'win32':
    import io
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')

sys.path.insert(0, os.path.dirname(__file__))
from _db_path import desktop_db_path  # noqa: E402

db_path = str(desktop_db_path())

try:
    conn = sqlite3.connect(db_path)
    cursor = conn.cursor()

    # 检查旧表是否存在
    cursor.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='cloud_image_configs'")
    old_table_exists = cursor.fetchone() is not None

    # 检查新表是否已存在
    cursor.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='gpt_image_configs'")
    new_table_exists = cursor.fetchone() is not None

    if old_table_exists and not new_table_exists:
        print("重命名表 cloud_image_configs -> gpt_image_configs...")
        cursor.execute("ALTER TABLE cloud_image_configs RENAME TO gpt_image_configs")
        conn.commit()
        print("[OK] 迁移成功！")
    elif new_table_exists:
        print("[SKIP] gpt_image_configs 表已存在，跳过迁移")
    else:
        print("[SKIP] cloud_image_configs 表不存在，跳过迁移")

    conn.close()
except Exception as e:
    print(f"[ERROR] 迁移失败: {e}")
    import traceback
    traceback.print_exc()
