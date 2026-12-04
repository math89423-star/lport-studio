#!/usr/bin/env python3
"""
export_desktop_db.py — 导出桌面 SQLite 数据库到可移植 JSON 文件
用途: 将 desktop 端数据导出为 JSON，以便在 server 端导入 MySQL

使用:
  python scripts/export_desktop_db.py [--output dump.json] [--db path/to/lport_desktop.db]

输出: JSON 文件，结构为 {table_name: [rows_as_dicts]}
"""

import argparse
import json
import os
import sqlite3
import sys
from datetime import datetime, date, timezone

# ---- 表插入顺序（拓扑排序，满足 FK 依赖） ----
TABLE_ORDER = [
    # 无 FK 依赖的表（第一批）
    "alembic_version",
    "gpu_configs",
    "llm_config",
    "cloud_engine_configs",
    "cloud_image_configs",          # 旧表，已重命名为 cloud_engine_configs，此处保留兼容
    "conversation_memory_records",
    "static_review_sessions",
    "copilot_sessions",

    # 依赖 copilot_sessions
    "copilot_messages",             # FK → copilot_sessions
    "structured_intent_records",    # FK → copilot_sessions

    # 核心业务表
    "workflow_templates",
    "param_schemas",                # FK → workflow_templates
    "workflow_runs",

    # 依赖上述表
    "workflow_presets",             # FK → param_schemas, workflow_templates
    "node_runs",                    # FK → workflow_runs
    "breakpoints",                  # FK → workflow_runs
    "execution_events",             # FK → workflow_runs, node_runs

    # 静态审查
    "review_proposal_records",      # FK → static_review_sessions
    "review_lint_failures",         # FK → static_review_sessions

    # 任务日志（依赖 structured_intent_records）
    "task_logs",                    # FK → structured_intent_records
]


def serialize_value(value):
    """将 SQLite 值序列化为 JSON 兼容格式"""
    if value is None:
        return None
    if isinstance(value, (datetime, date)):
        return value.isoformat()
    if isinstance(value, bytes):
        return value.decode("utf-8", errors="replace")
    if isinstance(value, (int, float, str, bool)):
        return value
    return str(value)


def export_database(db_path: str, output_path: str) -> dict:
    """导出整个 SQLite 数据库到 JSON"""
    if not os.path.exists(db_path):
        print(f"[ERROR] 数据库文件不存在: {db_path}")
        sys.exit(1)

    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    cur = conn.cursor()

    # 获取所有表名
    cur.execute("SELECT name FROM sqlite_master WHERE type='table' ORDER BY name")
    all_tables = [row[0] for row in cur.fetchall()]

    # 排序：先按 TABLE_ORDER，再追加未列出的表
    ordered = [t for t in TABLE_ORDER if t in all_tables]
    remaining = [t for t in all_tables if t not in ordered]
    final_order = ordered + remaining

    dump = {}
    stats = {}

    for table in final_order:
        cur.execute(f'SELECT COUNT(*) FROM [{table}]')
        row_count = cur.fetchone()[0]

        if row_count == 0:
            stats[table] = 0
            dump[table] = []
            continue

        cur.execute(f'SELECT * FROM [{table}]')
        columns = [desc[0] for desc in cur.description]
        rows = []
        for row in cur.fetchall():
            row_dict = {}
            for col in columns:
                row_dict[col] = serialize_value(row[col])
            rows.append(row_dict)

        dump[table] = rows
        stats[table] = len(rows)

    conn.close()

    # 写入 JSON
    with open(output_path, "w", encoding="utf-8") as f:
        json.dump(
            {
                "_meta": {
                    "exported_at": datetime.now(timezone.utc).isoformat(),
                    "source_db": db_path,
                    "source_type": "sqlite",
                    "table_order": final_order,
                    "table_stats": stats,
                    "total_rows": sum(stats.values()),
                },
                "data": dump,
            },
            f,
            ensure_ascii=False,
            indent=2,
            default=str,
        )

    return stats


def main():
    parser = argparse.ArgumentParser(description="导出桌面 SQLite 数据库到 JSON")
    parser.add_argument(
        "--db",
        default=None,
        help="SQLite 数据库路径 (默认: app/backend/instance/lport_desktop.db)",
    )
    parser.add_argument(
        "--output",
        default=None,
        help="输出 JSON 文件路径 (默认: app/backend/instance/desktop_dump.json)",
    )
    args = parser.parse_args()

    # 计算默认路径（相对于脚本所在目录的..即 backend 目录）
    script_dir = os.path.dirname(os.path.abspath(__file__))
    backend_dir = os.path.dirname(script_dir)  # scripts/.. = backend/

    db_path = args.db or os.path.join(backend_dir, "instance", "lport_desktop.db")
    output_path = args.output or os.path.join(backend_dir, "instance", "desktop_dump.json")

    print(f"源数据库: {db_path}")
    print(f"输出文件: {output_path}")
    print()

    stats = export_database(db_path, output_path)

    print("导出完成:")
    total = 0
    for table, count in stats.items():
        if count > 0:
            print(f"  {table}: {count} 行")
        total += count
    print(f"  ---")
    print(f"  总计: {total} 行")
    print(f"  空表: {sum(1 for c in stats.values() if c == 0)} 个")
    print()
    print(f"输出文件大小: {os.path.getsize(output_path):,} bytes")

    # 提示下一步
    print()
    print("=" * 60)
    print("下一步: 将此 JSON 文件复制到 server 端，运行:")
    print(f"  python scripts/import_to_mysql.py --input {os.path.basename(output_path)}")
    print("=" * 60)


if __name__ == "__main__":
    main()
