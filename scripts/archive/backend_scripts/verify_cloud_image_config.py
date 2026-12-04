"""
验证云端图像配置脚本

检查数据库中的云端图像配置是否与测试脚本一致
"""

from src.models.gpt_image_config_model import GptImageConfig
from src.core.extensions import db
from app import create_app

def verify_config():
    """验证云端图像配置"""
    app = create_app()

    with app.app_context():
        # 期望的配置（来自测试脚本）
        expected_model = "gpt-image-2"
        expected_provider = "vectorengine"
        expected_base_url = "https://api.vectorengine.ai"

        # 查询激活的配置
        active_config = GptImageConfig.query.filter_by(is_active=True).first()

        if not active_config:
            print("❌ 未找到激活的云端图像配置")
            print("\n建议：运行以下命令创建默认配置")
            print("python scripts/init_cloud_image_config.py")
            return False

        print("=== 当前激活的云端图像配置 ===")
        print(f"ID: {active_config.id}")
        print(f"名称: {active_config.name}")
        print(f"提供商: {active_config.provider}")
        print(f"模型: {active_config.model_name}")
        print(f"Base URL: {active_config.base_url}")
        print()

        # 验证关键字段
        issues = []

        if active_config.model_name != expected_model:
            issues.append(f"模型不匹配: {active_config.model_name} != {expected_model}")

        if active_config.provider != expected_provider:
            issues.append(f"提供商不匹配: {active_config.provider} != {expected_provider}")

        if active_config.base_url != expected_base_url:
            issues.append(f"Base URL 不匹配: {active_config.base_url} != {expected_base_url}")

        if issues:
            print("❌ 配置验证失败:")
            for issue in issues:
                print(f"  - {issue}")
            print("\n是否需要更新配置？(y/n)")
            return False
        else:
            print("✅ 配置验证通过！")
            print(f"✅ 模型: {active_config.model_name}")
            print(f"✅ 提供商: {active_config.provider}")
            print(f"✅ Base URL: {active_config.base_url}")
            return True

def update_config():
    """更新云端图像配置为测试脚本中的值"""
    app = create_app()

    with app.app_context():
        active_config = GptImageConfig.query.filter_by(is_active=True).first()

        if not active_config:
            print("❌ 未找到激活的配置，无法更新")
            return False

        print("正在更新配置...")

        # 更新为测试脚本中的值
        active_config.model_name = "gpt-image-2"
        active_config.provider = "vectorengine"
        active_config.base_url = "https://api.vectorengine.ai"

        db.session.commit()

        print("✅ 配置已更新")
        print(f"模型: {active_config.model_name}")
        print(f"提供商: {active_config.provider}")
        print(f"Base URL: {active_config.base_url}")

        return True

if __name__ == "__main__":
    import sys

    if len(sys.argv) > 1 and sys.argv[1] == "--update":
        update_config()
    else:
        verify_config()
