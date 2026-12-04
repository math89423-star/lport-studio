#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
数据库迁移：添加 param_schema_id 列

修复错误：
- workflow_templates 表缺少 param_schema_id 列
- workflow_presets 表缺少 param_schema_id 列
"""

import sys
import os

# 添加项目根目录到 Python 路径
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app import create_app
from src.core.extensions import db

def run_migration():
    """执行数据库迁移"""
    app = create_app()

    with app.app_context():
        print("=" * 60)
        print("开始数据库迁移：添加 param_schema_id 列")
        print("=" * 60)

        # 1. 检查并添加 workflow_templates.param_schema_id
        try:
            print("\n1. 检查 workflow_templates 表...")
            result = db.session.execute(db.text("PRAGMA table_info(workflow_templates)"))
            columns = [row[1] for row in result]

            if 'param_schema_id' not in columns:
                print("   缺少 param_schema_id 列，正在添加...")
                db.session.execute(db.text("ALTER TABLE workflow_templates ADD COLUMN param_schema_id INTEGER"))
                db.session.commit()
                print("   workflow_templates.param_schema_id 添加成功")
            else:
                print("   workflow_templates.param_schema_id 已存在")
        except Exception as e:
            print(f"   迁移 workflow_templates 失败: {e}")
            db.session.rollback()

        # 2. 检查并添加 workflow_presets.param_schema_id
        try:
            print("\n2. 检查 workflow_presets 表...")
            result = db.session.execute(db.text("PRAGMA table_info(workflow_presets)"))
            columns = [row[1] for row in result]

            if 'param_schema_id' not in columns:
                print("   缺少 param_schema_id 列，正在添加...")
                db.session.execute(db.text("ALTER TABLE workflow_presets ADD COLUMN param_schema_id INTEGER"))
                db.session.commit()
                print("   workflow_presets.param_schema_id 添加成功")
            else:
                print("   workflow_presets.param_schema_id 已存在")
        except Exception as e:
            print(f"   迁移 workflow_presets 失败: {e}")
            db.session.rollback()

        print("\n" + "=" * 60)
        print("数据库迁移完成！")
        print("=" * 60)

if __name__ == "__main__":
    run_migration()
