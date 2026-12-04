"""
数据修复脚本：将数据库中的 cloud_image 引擎类型更新为 gpt_image

背景：
重命名后，数据库中可能还有旧的 engine_type='cloud_image' 记录，
需要更新为 'gpt_image'
"""
import sys
import os

# 添加项目路径
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

from src import create_app
from src.core.extensions import db
from src.models.config_model import GPUConfig

def fix_engine_types():
    """修复数据库中的引擎类型"""
    app = create_app()

    with app.app_context():
        # 查找所有 cloud_image 类型的配置
        old_configs = GPUConfig.query.filter_by(engine_type='cloud_image').all()

        if not old_configs:
            print("[OK] 没有需要修复的配置")
            return

        print(f"[INFO] 找到 {len(old_configs)} 个需要修复的配置")

        for cfg in old_configs:
            print(f"  - 修复配置 ID={cfg.id}, name={cfg.name}")
            cfg.engine_type = 'gpt_image'

        db.session.commit()
        print(f"[OK] 已修复 {len(old_configs)} 个配置")

if __name__ == "__main__":
    fix_engine_types()
