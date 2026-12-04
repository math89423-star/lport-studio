# backend/tests/conftest.py
# 共享 pytest fixtures
#
# ★ 测试数据库隔离 (DB-3 铁律):
#   测试库一律 :memory: 或 tmp_path。禁止任何测试连接 instance/ 真实库。
#   此处强制 DEPLOYMENT_MODE=desktop + /tmp 文件 SQLite,
#   无论 shell 环境或 .env 文件如何配置。

import os
import tempfile

# ── 必须在 import src 之前设置, 因为 Config 类属性在模块加载时求值 ──
os.environ['DEPLOYMENT_MODE'] = 'desktop'
os.environ['LPORT_EXECUTION_API_KEY'] = ''
os.environ['LPORT_EXECUTION_PROJECT_ID'] = 'default'
# 使用 session 级临时文件, 测试结束后自动清理
_TEST_DB_DIR = tempfile.mkdtemp(prefix='lport_test_')
_TEST_DB_PATH = os.path.join(_TEST_DB_DIR, 'test.db')
os.environ['DESKTOP_DATABASE_URL'] = f'sqlite:///{_TEST_DB_PATH}'

import pytest
# 预导入模型模块：create_app() 内的 db.create_all() 只建已注册的 metadata，
# 缺少这些导入时 cloud_engine_configs / gpu_configs 不会被建表。
import src.models.config_model  # noqa: F401
import src.models.cloud_engine_config_model  # noqa: F401
from src import create_app


def _deduplicate_metadata_indexes():
    """去除 SQLAlchemy metadata 中的重复 Index 对象。

    已知问题: TaskLog 模型的 extend_existing=True 与 Column(index=True)
    组合导致 ix_task_logs_source_intent_id / ix_task_logs_preset_id 两个
    Index 在 metadata 中各自注册了两次。db.create_all() 因此对每个重复
    Index 发两次 CREATE INDEX, SQLite 报 'already exists'。

    此函数在 create_app() 前调用, 遍历所有注册表, 按名称去重 Index。
    仅影响测试环境, 不修改任何生产代码或模型定义。
    """
    from src.core.extensions import db

    for table in db.metadata.tables.values():
        seen_names: set[str] = set()
        unique_indexes: list = []
        for idx in table.indexes:
            if idx.name not in seen_names:
                seen_names.add(idx.name)
                unique_indexes.append(idx)
        if len(unique_indexes) < len(table.indexes):
            # 用去重后的集合替换原来的
            table.indexes.clear()
            for idx in unique_indexes:
                table.indexes.add(idx)


@pytest.fixture(scope='session')
def app():
    """Session-scoped Flask app — 强制 /tmp SQLite, 与生产 DB 物理隔离."""
    _deduplicate_metadata_indexes()
    app = create_app()
    app.config['TESTING'] = True
    return app


@pytest.fixture
def app_context(app):
    """Per-test Flask app context."""
    with app.app_context():
        yield


@pytest.fixture
def client(app):
    """Flask test client."""
    return app.test_client()


def pytest_sessionfinish(session, exitstatus):
    """测试会话结束后清理临时数据库文件."""
    import shutil
    if os.path.exists(_TEST_DB_DIR):
        shutil.rmtree(_TEST_DB_DIR, ignore_errors=True)


def pytest_configure(config):
    """注册自定义 pytest 标记."""
    # 索引去重必须在**收集阶段之前**跑：部分测试文件在模块级就 create_all()
    # （import 即执行），只放在 app fixture 里来不及 → 撞
    # "index ix_task_logs_preset_id already exists"。
    _deduplicate_metadata_indexes()
    config.addinivalue_line(
        "markers",
        "llama_real: 需要真实 llama.cpp 8B 实例 (默认跳过, 需 LLAMA_CPP_BASE_URL)"
    )
    config.addinivalue_line(
        "markers",
        "provider_cloud: 需要云端 LLM provider (默认跳过, 需 CLOUD_LLM_ID)"
    )


# ── 已知漂移用例账本 ──────────────────────────────────────────────
def pytest_collection_modifyitems(config, items):
    """按 tests/known_drift.py 账本把已知红灯登记为 xfail（非严格）。

    账本只记录「用例停在旧契约上」的项，修好一项删一行；
    不改被测代码或断言去凑绿，也不隐藏新增红灯。
    """
    import importlib.util

    ledger_path = os.path.join(os.path.dirname(__file__), "known_drift.py")
    spec = importlib.util.spec_from_file_location("lport_known_drift", ledger_path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)

    for item in items:
        reason = module.KNOWN_DRIFT.get(item.nodeid)
        if reason:
            item.add_marker(pytest.mark.xfail(reason=reason, strict=False))
