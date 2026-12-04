from logging.config import fileConfig
import sys
import os

from sqlalchemy import engine_from_config
from sqlalchemy import pool

from alembic import context

# 添加项目根目录到 sys.path
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

# 导入 Flask app 和 db
from src import create_app
from src.core.extensions import db

# 导入所有模型（确保 Alembic 能检测到所有表）
from src.models.workflow_template import WorkflowTemplate
from src.models.task_log import TaskLog
from src.models.chat_model import CopilotSession, CopilotMessage
from src.models.config_model import GPUConfig, LLMConfig
from src.models.copilot_models import StructuredIntentRecord, AssetMetadataRecord
from src.models.execution_models import WorkflowRun, NodeRun, ExecutionEvent, Breakpoint

# this is the Alembic Config object, which provides
# access to the values within the .ini file in use.
config = context.config

# Interpret the config file for Python logging.
# This line sets up loggers basically.
if config.config_file_name is not None:
    fileConfig(config.config_file_name)

# 创建 Flask app 并获取数据库 URL
app = create_app()
config.set_main_option('sqlalchemy.url', app.config['SQLALCHEMY_DATABASE_URI'])

# add your model's MetaData object here
# for 'autogenerate' support
target_metadata = db.metadata


def run_migrations_offline() -> None:
    """Run migrations in 'offline' mode.

    This configures the context with just a URL
    and not an Engine, though an Engine is acceptable
    here as well.  By skipping the Engine creation
    we don't even need a DBAPI to be available.

    Calls to context.execute() here emit the given string to the
    script output.

    """
    url = config.get_main_option("sqlalchemy.url")
    context.configure(
        url=url,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
        compare_type=True,  # 检测类型变化
        compare_server_default=True,  # 检测默认值变化
    )

    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    """Run migrations in 'online' mode.

    In this scenario we need to create an Engine
    and associate a connection with the context.

    """
    # 使用 Flask app 的数据库连接
    with app.app_context():
        connectable = db.engine

        with connectable.connect() as connection:
            context.configure(
                connection=connection,
                target_metadata=target_metadata,
                compare_type=True,  # 检测类型变化
                compare_server_default=True,  # 检测默认值变化
            )

            with context.begin_transaction():
                context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
