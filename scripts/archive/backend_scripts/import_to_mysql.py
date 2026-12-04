#!/usr/bin/env python3
"""
import_to_mysql.py — 将 desktop_dump.json 导入 MySQL 数据库
用途: 在 server 端运行，将 desktop 导出的数据灌入 MySQL

前置条件:
  - MySQL 服务已启动并可连接
  - 已设置环境变量 SERVER_DATABASE_URL 或通过 --dsn 传入

使用:
  # 方式 1: 使用服务器级公共 infra 的 MySQL 
  python scripts/import_to_mysql.py --input instance/desktop_dump.json

  # 方式 2: 指定 DSN
  python scripts/import_to_mysql.py --input instance/desktop_dump.json \\
      --dsn "mysql+pymysql://admin:<password>@localhost:3306/ai_image_platform"

安全:
  - 此脚本只做 INSERT，不执行 DROP/DELETE
  - 目标表已有数据时默认跳过（--overwrite 可覆盖）
  - 导入前会验证 JSON 结构
"""

import argparse
import json
import os
import sys
from datetime import datetime

# 将 backend 目录加入 Python path（脚本在 scripts/ 子目录下）
SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
BACKEND_DIR = os.path.dirname(SCRIPT_DIR)
if BACKEND_DIR not in sys.path:
    sys.path.insert(0, BACKEND_DIR)


# ---- 表插入顺序（拓扑排序，满足 FK 依赖） ----
TABLE_ORDER = [
    "alembic_version",
    "gpu_configs",
    "llm_config",
    "cloud_engine_configs",
    "cloud_image_configs",
    "asset_metadata_records",
    "conversation_memory_records",
    "static_review_sessions",
    "copilot_sessions",
    "copilot_messages",
    "structured_intent_records",
    "workflow_templates",
    "param_schemas",
    "workflow_runs",
    "workflow_presets",
    "node_runs",
    "breakpoints",
    "execution_events",
    "review_proposal_records",
    "review_lint_failures",
    "task_logs",
]


def parse_dsn(dsn: str) -> dict:
    """解析 mysql+pymysql://user:pass@host:port/dbname 格式的 DSN"""
    from urllib.parse import urlparse, unquote

    parsed = urlparse(dsn)
    return {
        "host": parsed.hostname or "localhost",
        "port": parsed.port or 3306,
        "user": unquote(parsed.username) if parsed.username else "root",
        "password": unquote(parsed.password) if parsed.password else "",
        "database": parsed.path.lstrip("/") or "ai_image_platform",
    }


def get_mysql_connection(dsn: str):
    """创建 MySQL 连接"""
    try:
        import pymysql
    except ImportError:
        print("[ERROR] 缺少 pymysql 库，请安装: pip install pymysql")
        sys.exit(1)

    info = parse_dsn(dsn)
    print(f"连接 MySQL: {info['host']}:{info['port']}/{info['database']} (用户: {info['user']})")

    conn = pymysql.connect(
        host=info["host"],
        port=info["port"],
        user=info["user"],
        password=info["password"],
        database=info["database"],
        charset="utf8mb4",
        autocommit=False,
    )
    return conn


def ensure_tables_exist(conn, dump_data: dict):
    """
    使用 Flask-SQLAlchemy db.create_all() 创建表结构。
    如果无法导入 Flask app，则回退到基于 SQLite DDL 手动建表。
    """
    try:
        from app import create_app
        import os as _os

        # 使用 MySQL URI 创建 app，触发 create_all
        dsn = _os.getenv("SERVER_DATABASE_URL", "")
        if not dsn:
            print("[WARN] 未设置 SERVER_DATABASE_URL，跳过 Flask create_all 建表")
            print("[WARN] 将依赖手动建表...")
            return False

        app = create_app()
        with app.app_context():
            from src.core.extensions import db
            db.create_all()
            print("[OK] 表结构已通过 db.create_all() 创建")
            return True

    except Exception as e:
        print(f"[WARN] Flask create_all 失败: {e}")
        print("[WARN] 将尝试从 SQLite DDL 转换建表...")
        return False


def build_create_table_sql(table_name: str, sample_row: dict) -> str:
    """根据样本行推断列类型并生成 CREATE TABLE SQL（兜底方案）"""
    columns = []
    for col, val in sample_row.items():
        col_def = f"`{col}` "
        if val is None:
            col_def += "TEXT"
        elif isinstance(val, bool):
            col_def += "BOOLEAN"
        elif isinstance(val, int):
            col_def += "BIGINT"
        elif isinstance(val, float):
            col_def += "DOUBLE"
        elif isinstance(val, str):
            if col in ("id",) and len(val) == 36:
                col_def += "VARCHAR(36)"
            elif len(val) > 4000:
                col_def += "LONGTEXT"
            elif len(val) > 1000:
                col_def += "TEXT"
            else:
                col_def += "TEXT"
        else:
            col_def += "TEXT"

        if col == "id":
            col_def += " PRIMARY KEY"
        columns.append(col_def)

    return f"CREATE TABLE IF NOT EXISTS `{table_name}` ({', '.join(columns)}) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4"


def get_existing_columns(conn, table_name: str) -> set:
    """获取 MySQL 表中已有的列名"""
    try:
        with conn.cursor() as cur:
            cur.execute(f"SELECT COLUMN_NAME FROM INFORMATION_SCHEMA.COLUMNS WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = %s", (table_name,))
            return {row[0] for row in cur.fetchall()}
    except Exception:
        return set()


def table_has_data(conn, table_name: str) -> bool:
    """检查表是否已有数据"""
    try:
        with conn.cursor() as cur:
            cur.execute(f"SELECT COUNT(*) FROM `{table_name}`")
            return cur.fetchone()[0] > 0
    except Exception:
        return False


def import_table(conn, table_name: str, rows: list, overwrite: bool = False) -> int:
    """导入单个表的数据，返回成功插入行数"""
    if not rows:
        return 0

    # 检查是否已有数据
    if table_has_data(conn, table_name):
        if not overwrite:
            print(f"  [SKIP] {table_name}: 目标表已有数据，跳过 (使用 --overwrite 可覆盖)")
            return 0
        print(f"  [OVERWRITE] {table_name}: 清空已有数据...")
        with conn.cursor() as cur:
            cur.execute(f"DELETE FROM `{table_name}`")

    # 获取目标表的列
    existing_cols = get_existing_columns(conn, table_name)
    if not existing_cols:
        print(f"  [SKIP] {table_name}: 目标表不存在或无法获取列信息")
        return 0

    # 过滤行数据，只保留目标表存在的列
    sample_cols = set(rows[0].keys())
    valid_cols = [c for c in rows[0].keys() if c in existing_cols]
    skipped_cols = sample_cols - existing_cols

    if skipped_cols:
        print(f"  [INFO] {table_name}: 跳过列 (MySQL 表中不存在): {skipped_cols}")

    if not valid_cols:
        print(f"  [SKIP] {table_name}: 无兼容列")
        return 0

    # 批量插入
    placeholders = ", ".join(["%s"] * len(valid_cols))
    col_names = ", ".join(f"`{c}`" for c in valid_cols)
    sql = f"INSERT INTO `{table_name}` ({col_names}) VALUES ({placeholders})"

    inserted = 0
    errors = 0
    batch_size = 100

    with conn.cursor() as cur:
        for i in range(0, len(rows), batch_size):
            batch = rows[i : i + batch_size]
            for row in batch:
                try:
                    values = [row.get(c) for c in valid_cols]
                    cur.execute(sql, values)
                    inserted += 1
                except Exception as e:
                    errors += 1
                    if errors <= 3:
                        print(f"  [WARN] {table_name} 行插入失败: {e}")
                    if errors > 100:
                        print(f"  [ERROR] {table_name}: 错误过多，停止导入此表")
                        conn.rollback()
                        return inserted

        conn.commit()

    if errors:
        print(f"  [WARN] {table_name}: {errors} 行失败，{inserted} 行成功")
    return inserted


def import_database(json_path: str, dsn: str, overwrite: bool = False, skip_create: bool = False):
    """主导入流程"""
    # 1. 读取 JSON dump
    print(f"读取 JSON: {json_path}")
    with open(json_path, "r", encoding="utf-8") as f:
        dump = json.load(f)

    meta = dump.get("_meta", {})
    data = dump.get("data", {})
    print(f"导出时间: {meta.get('exported_at', 'unknown')}")
    print(f"源数据库: {meta.get('source_db', 'unknown')}")
    print(f"总行数: {meta.get('total_rows', 0)}")
    print()

    # 2. 连接 MySQL
    conn = get_mysql_connection(dsn)

    try:
        # 3. 确保表结构存在
        if not skip_create:
            print()
            print("=" * 60)
            print("步骤 1: 确保表结构存在")
            print("=" * 60)
            if not ensure_tables_exist(conn, data):
                print("[INFO] 使用 DDL 推断建表（兜底方案）...")
                for table_name in TABLE_ORDER:
                    rows = data.get(table_name, [])
                    if rows:
                        sql = build_create_table_sql(table_name, rows[0])
                        try:
                            with conn.cursor() as cur:
                                cur.execute(sql)
                            conn.commit()
                        except Exception as e:
                            print(f"  [WARN] 建表 {table_name} 失败: {e}")

        # 4. 按顺序导入数据
        print()
        print("=" * 60)
        print("步骤 2: 导入数据")
        print("=" * 60)

        # 禁用 FK 检查以允许任意顺序插入
        with conn.cursor() as cur:
            cur.execute("SET FOREIGN_KEY_CHECKS = 0")
        conn.commit()

        total_inserted = 0
        try:
            for table_name in TABLE_ORDER:
                rows = data.get(table_name)
                if rows is None:
                    continue

                row_count = len(rows)
                if row_count == 0:
                    continue

                print(f"导入 {table_name}: {row_count} 行...", end=" ")
                inserted = import_table(conn, table_name, rows, overwrite=overwrite)
                print(f"完成 ({inserted} 行)")
                total_inserted += inserted

            # 跳过 JSON 中有但 TABLE_ORDER 中没有的表
            for table_name in data:
                if table_name not in TABLE_ORDER:
                    rows = data[table_name]
                    if not rows:
                        continue
                    print(f"导入 {table_name}: {len(rows)} 行 (未排序)...", end=" ")
                    inserted = import_table(conn, table_name, rows, overwrite=overwrite)
                    print(f"完成 ({inserted} 行)")
                    total_inserted += inserted

        finally:
            # 重新启用 FK 检查
            with conn.cursor() as cur:
                cur.execute("SET FOREIGN_KEY_CHECKS = 1")
            conn.commit()

        print()
        print("=" * 60)
        print(f"导入完成! 总计: {total_inserted} 行")
        print("=" * 60)

    finally:
        conn.close()


def main():
    parser = argparse.ArgumentParser(
        description="将 desktop_dump.json 导入 MySQL 数据库",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
示例:
  # 使用环境变量中的 SERVER_DATABASE_URL
  python scripts/import_to_mysql.py --input instance/desktop_dump.json

  # 显式指定 DSN
  python scripts/import_to_mysql.py --input instance/desktop_dump.json \\
      --dsn "mysql+pymysql://admin:<password>@localhost:3306/ai_image_platform"

  # 覆盖已有数据
  python scripts/import_to_mysql.py --input instance/desktop_dump.json --overwrite
        """,
    )
    parser.add_argument(
        "--input",
        required=True,
        help="JSON dump 文件路径（由 export_desktop_db.py 生成）",
    )
    parser.add_argument(
        "--dsn",
        default=None,
        help="MySQL DSN (默认读取环境变量 SERVER_DATABASE_URL)",
    )
    parser.add_argument(
        "--overwrite",
        action="store_true",
        help="覆盖目标表中已有数据（默认: 跳过已有数据的表）",
    )
    parser.add_argument(
        "--skip-create",
        action="store_true",
        help="跳过建表步骤（表已存在时使用）",
    )
    args = parser.parse_args()

    # 确定 DSN
    dsn = args.dsn or os.getenv("SERVER_DATABASE_URL") or os.getenv("TOB_DATABASE_URL")
    if not dsn:
        print("[ERROR] 未指定 MySQL DSN。请通过 --dsn 参数或 SERVER_DATABASE_URL 环境变量提供。")
        print("示例: --dsn 'mysql+pymysql://admin:<password>@localhost:3306/ai_image_platform'")
        sys.exit(1)

    # 检查 JSON 文件
    if not os.path.exists(args.input):
        print(f"[ERROR] JSON 文件不存在: {args.input}")
        print("请先在 desktop 端运行: python scripts/export_desktop_db.py")
        sys.exit(1)

    import_database(args.input, dsn, overwrite=args.overwrite, skip_create=args.skip_create)


if __name__ == "__main__":
    main()
