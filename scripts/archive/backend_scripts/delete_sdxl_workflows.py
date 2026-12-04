# delete_sdxl_workflows.py
"""
删除已导入的 SDXL 工作流
"""
import os
import sys
import io

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), 'backend')))

from app import create_app
from src.core.extensions import db
from src.models.workflow_template import WorkflowTemplate

def delete_workflows():
    app = create_app()
    with app.app_context():
        print("🗑️  删除 SDXL 工作流...\n")

        t2m = WorkflowTemplate.query.filter_by(name="SDXL 文生图核心流程").first()
        m2m = WorkflowTemplate.query.filter_by(name="SDXL 多控制网核心流程").first()

        if t2m:
            db.session.delete(t2m)
            print(f"✅ 删除: {t2m.name}")

        if m2m:
            db.session.delete(m2m)
            print(f"✅ 删除: {m2m.name}")

        db.session.commit()
        print("\n🎉 删除完成！")

if __name__ == '__main__':
    delete_workflows()
