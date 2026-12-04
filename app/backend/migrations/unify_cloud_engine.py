"""数据库迁移：统一云端引擎到 cloud

变更：
1. 重命名表 gpt_image_configs / cloud_image_configs → cloud_engine_configs
2. workflow_templates.target_engine 中所有 gpt_image / cloud_image → cloud
3. param_schemas.engine_type 中所有 gpt_image / cloud_image → cloud
4. task_logs.engine_type / task_type 中所有 gpt_image / cloud_image → cloud
5. gpu_configs.engine_type 中所有 gpt_image / cloud_image → cloud
6. param_schemas 增加 provider 列（cloud 引擎下区分 gpt_image / flux / gemini ...）
   - 回填：engine_type='cloud' 且 name 含 'Flux'|'flux' → provider='flux'
   - 其他 engine_type='cloud' 历史记录 → provider='gpt_image'
"""
import os
import sys
import sqlite3

if sys.platform == 'win32':
    import io
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')

# 权威数据库路径来自 migrations/_db_path.py，和 Flask 运行时保持一致
sys.path.insert(0, os.path.dirname(__file__))
from _db_path import desktop_db_path  # noqa: E402

db_path = str(desktop_db_path())


def table_exists(cur: sqlite3.Cursor, name: str) -> bool:
    cur.execute("SELECT name FROM sqlite_master WHERE type='table' AND name=?", (name,))
    return cur.fetchone() is not None


def column_exists(cur: sqlite3.Cursor, table: str, column: str) -> bool:
    cur.execute(f"PRAGMA table_info({table})")
    return any(row[1] == column for row in cur.fetchall())


def main():
    if not os.path.exists(db_path):
        print(f"[SKIP] 数据库不存在: {db_path}")
        return

    conn = sqlite3.connect(db_path)
    try:
        cur = conn.cursor()

        # 1. 表重命名
        if table_exists(cur, 'cloud_engine_configs'):
            print("[SKIP] cloud_engine_configs 已存在")
        elif table_exists(cur, 'gpt_image_configs'):
            print("重命名 gpt_image_configs → cloud_engine_configs ...")
            cur.execute("ALTER TABLE gpt_image_configs RENAME TO cloud_engine_configs")
        elif table_exists(cur, 'cloud_image_configs'):
            print("重命名 cloud_image_configs → cloud_engine_configs ...")
            cur.execute("ALTER TABLE cloud_image_configs RENAME TO cloud_engine_configs")
        else:
            print("[INFO] 未发现旧云端配置表，跳过表重命名")

        # 2. 引擎枚举字符串统一
        update_targets = [
            ('workflow_templates', 'target_engine'),
            ('param_schemas', 'engine_type'),
            ('task_logs', 'engine_type'),
            ('task_logs', 'task_type'),
            ('gpu_configs', 'engine_type'),
        ]
        for table, col in update_targets:
            if not table_exists(cur, table) or not column_exists(cur, table, col):
                continue
            cur.execute(
                f"UPDATE {table} SET {col} = 'cloud' WHERE {col} IN ('gpt_image', 'cloud_image')"
            )
            print(f"[OK] {table}.{col}: 影响 {cur.rowcount} 行")

        # 3. param_schemas 增加 provider 列并回填
        if table_exists(cur, 'param_schemas'):
            if not column_exists(cur, 'param_schemas', 'provider'):
                print("添加列 param_schemas.provider ...")
                cur.execute("ALTER TABLE param_schemas ADD COLUMN provider VARCHAR(50)")

            # 回填 flux：名称中含 'flux'（不区分大小写）
            cur.execute(
                """
                UPDATE param_schemas
                   SET provider = 'flux'
                 WHERE engine_type = 'cloud'
                   AND provider IS NULL
                   AND LOWER(name) LIKE '%flux%'
                """
            )
            print(f"[OK] param_schemas.provider='flux' 回填: {cur.rowcount} 行")

            # 回填 gpt_image：engine_type='cloud' 且没 provider 的其余条目
            cur.execute(
                """
                UPDATE param_schemas
                   SET provider = 'gpt_image'
                 WHERE engine_type = 'cloud'
                   AND provider IS NULL
                """
            )
            print(f"[OK] param_schemas.provider='gpt_image' 回填: {cur.rowcount} 行")

        conn.commit()
        print("[OK] 云端引擎统一迁移完成")

    except Exception as e:
        conn.rollback()
        print(f"[ERROR] 迁移失败: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)
    finally:
        conn.close()


if __name__ == '__main__':
    main()
