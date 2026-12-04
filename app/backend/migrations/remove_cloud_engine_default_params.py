"""
移除 CloudEngineConfig 的 default_size, default_quality, default_format 字段

这三个字段在云端引擎配置中是冗余的：
1. 参数面单（ParamSchema.fields）中每个参数本身就有 default 属性
2. 用户创建任务时会通过参数面单填写这些值
3. 兜底逻辑可以直接使用硬编码的默认值

执行时间: 2026-05-12
"""
import sys
from pathlib import Path

# 添加项目根目录到 Python 路径
backend_dir = Path(__file__).parent.parent
sys.path.insert(0, str(backend_dir))

from src.core.extensions import db
from src.models.cloud_engine_config_model import CloudEngineConfig
from src.infrastructure.deployment import get_deployment_context


def get_db_path():
    """获取数据库路径"""
    # 直接使用标准路径
    return backend_dir / 'instance' / 'lport_desktop.db'


def migrate():
    """执行迁移：删除三个字段"""
    import sqlite3

    db_path = get_db_path()
    print(f"数据库路径: {db_path}")

    if not Path(db_path).exists():
        print(f"数据库文件不存在: {db_path}")
        return

    conn = sqlite3.connect(db_path)
    cursor = conn.cursor()

    try:
        # 检查表是否存在
        cursor.execute("""
            SELECT name FROM sqlite_master
            WHERE type='table' AND name='cloud_engine_configs'
        """)
        if not cursor.fetchone():
            print("表 cloud_engine_configs 不存在，跳过迁移")
            return

        # 检查字段是否存在
        cursor.execute("PRAGMA table_info(cloud_engine_configs)")
        columns = {row[1] for row in cursor.fetchall()}

        fields_to_remove = {'default_size', 'default_quality', 'default_format'}
        existing_fields = fields_to_remove & columns

        if not existing_fields:
            print("字段已经不存在，无需迁移")
            return

        print(f"发现需要删除的字段: {existing_fields}")

        # SQLite 不支持 DROP COLUMN，需要重建表
        print("开始重建表...")

        # 1. 创建新表（不包含要删除的字段）
        cursor.execute("""
            CREATE TABLE cloud_engine_configs_new (
                id INTEGER PRIMARY KEY,
                name VARCHAR(50) NOT NULL,
                provider VARCHAR(50) NOT NULL DEFAULT 'gpt_image',
                api_key VARCHAR(200) NOT NULL,
                base_url VARCHAR(200) NOT NULL DEFAULT 'https://api.vectorengine.ai',
                model_name VARCHAR(100) NOT NULL DEFAULT 'gpt-image-2',
                is_active BOOLEAN DEFAULT 0,
                default_background VARCHAR(20) NOT NULL DEFAULT 'auto',
                default_moderation VARCHAR(20) NOT NULL DEFAULT 'auto',
                created_at DATETIME,
                updated_at DATETIME
            )
        """)

        # 2. 复制数据（排除要删除的字段）
        cursor.execute("""
            INSERT INTO cloud_engine_configs_new
            (id, name, provider, api_key, base_url, model_name, is_active,
             default_background, default_moderation, created_at, updated_at)
            SELECT id, name, provider, api_key, base_url, model_name, is_active,
                   default_background, default_moderation, created_at, updated_at
            FROM cloud_engine_configs
        """)

        # 3. 删除旧表
        cursor.execute("DROP TABLE cloud_engine_configs")

        # 4. 重命名新表
        cursor.execute("ALTER TABLE cloud_engine_configs_new RENAME TO cloud_engine_configs")

        conn.commit()
        print("迁移完成：已删除 default_size, default_quality, default_format 字段")

        # 验证
        cursor.execute("PRAGMA table_info(cloud_engine_configs)")
        remaining_columns = [row[1] for row in cursor.fetchall()]
        print(f"当前字段列表: {remaining_columns}")

    except Exception as e:
        conn.rollback()
        print(f"迁移失败: {e}")
        raise
    finally:
        conn.close()


if __name__ == '__main__':
    print("=" * 60)
    print("移除 CloudEngineConfig 冗余字段迁移")
    print("=" * 60)
    migrate()
    print("=" * 60)
