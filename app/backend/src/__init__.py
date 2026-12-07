# backend/app/__init__.py
from flask import Flask
from flask_cors import CORS
import os
import atexit

from src.core.config import Config
from src.core.extensions import db, task_queue
from src.utils.logger import global_logger
from src.core.celery_app import create_task_queue
from src.core import extensions
from src.models.chat_model import CopilotSession, CopilotMessage
from src.models.cloud_engine_config_model import CloudEngineConfig
from src.models.conversation_memory_model import ConversationMemoryRecord
from src.models.execution_job import ExecutionJob, ExecutionReceipt, ExecutionSlot
from src.models.steward import StewardApproval, StewardAudit, StewardJob
from src.services.cluster.health_watchdog import GPUWatchdog
from src.core.init_templates import init_builtin_templates, ensure_cloud_runtime_node
from src.api import register_blueprints
from src.api.middleware import register_error_handlers
from src.api.middleware.request_logger import register_request_logger
from src.infrastructure.observability import init_tracer
from src.infrastructure.plugin_loader import PluginLoader, get_plugin_repository
from src.utils.crash_recovery import recover_crash_state
from pathlib import Path


def create_app(config_class=Config, role: str = 'api'):
    app = Flask(__name__)
    is_queue_worker = role == 'queue_worker'

    # HF Hub 离线模式: gchar 等库的角色数据已预缓存至本地, 日常运行禁止发
    # HEAD 请求检查更新。用户通过"系统设置 → 资源库更新"按钮手动触发刷新,
    # 届时更新端点会临时放开网络。
    os.environ.setdefault("HF_HUB_OFFLINE", "1")

    # 消毒 no_proxy/NO_PROXY：裸中括号条目（如 [::1]）会让 httpx 0.28 在
    # trust_env=True 时构造 client 直接炸 InvalidURL，全站 LLM/VLM 跟着全灭。
    # 去掉该条目后 '::1' 本体仍在，直连语义不变。必须在任何 httpx client
    # 建出来之前执行一次。
    try:
        from src.infrastructure.http.client import sanitize_no_proxy_env
        if sanitize_no_proxy_env():
            global_logger.info("🧹 已清理 no_proxy/NO_PROXY 中的裸中括号条目（防 httpx 解析崩溃）")
    except Exception as e:
        global_logger.warning(f"⚠️ no_proxy 消毒失败（不影响启动）: {e}")

    # 关闭 Werkzeug 默认 HTTP 访问日志（避免 GET /api/settings/gpu 等轮询日志刷屏）
    import logging as _logging
    _logging.getLogger('werkzeug').setLevel(_logging.WARNING)

    global_logger.info("🔥 AiImagePlatform 启动中: 初始化 Flask 核心应用...")

    # 1. 初始化分布式追踪（必须在其他初始化之前）
    init_tracer()
    global_logger.info("📊 OpenTelemetry 追踪已初始化")

    # CORS 配置优化 - 支持跨域访问
    CORS(app,
         resources={
             r"/api/*": {
                 "origins": "*",
                 "methods": ["GET", "POST", "PUT", "DELETE", "OPTIONS", "PATCH"],
                 "allow_headers": ["Content-Type", "Authorization", "X-Requested-With", "Accept", "X-LPort-Execution-Key"],
                 "expose_headers": ["Content-Range", "X-Content-Range"],
                 "supports_credentials": True,
                 "max_age": 3600
             }
         })

    app.config.from_object(config_class)

    # 2. 自动 instrument Flask（追踪所有 HTTP 请求）
    from opentelemetry.instrumentation.flask import FlaskInstrumentor
    from opentelemetry.instrumentation.sqlalchemy import SQLAlchemyInstrumentor
    from opentelemetry.instrumentation.requests import RequestsInstrumentor

    FlaskInstrumentor().instrument_app(app)
    RequestsInstrumentor().instrument()
    global_logger.info("🔍 Flask/Requests 自动追踪已启用")

    # 3. 初始化基础扩展
    db.init_app(app)

    # 3.5 持久任务队列（API 只入队；独立 worker 串行消费）
    extensions.task_queue = create_task_queue(app.config, app)
    global_logger.info(f"🚀 持久任务队列已初始化 | role={role}")

    # 5. 注册全局错误处理器
    register_error_handlers(app)

    # 6. 注册请求日志中间件
    register_request_logger(app)
    global_logger.info("📝 请求日志中间件已启用")

    # 7. 统一注册所有蓝图
    register_blueprints(app)

    # 8. 初始化插件系统（DDD 架构）
    _init_plugin_system(app)

    # 9. 时序调整！必须先建表，再启动线程！
    if os.environ.get('WERKZEUG_RUN_MAIN') == 'true' or not app.debug:
        with app.app_context():
            # Instrument SQLAlchemy（追踪数据库查询）- 默认关闭，避免每条 SQL 都刷屏
            # 需要定位 N+1/慢查询时：设 OTEL_INSTRUMENT_SQL=true 并配合 OTEL_EXPORTER_TYPE=console/otlp
            from src.infrastructure.observability.trace_config import TraceConfig
            if TraceConfig.instrument_sqlalchemy():
                SQLAlchemyInstrumentor().instrument(engine=db.engine)
                global_logger.info("🗄️ SQLAlchemy 自动追踪已启用 (OTEL_INSTRUMENT_SQL=true)")

            # 第〇步：启用 SQLite WAL 模式 + busy_timeout
            # WAL 允许并发读写（后台线程写不阻塞 API 轮询读）
            # Engine 类级别事件监听器，覆盖 Flask-SQLAlchemy 惰性创建的所有引擎
            from sqlalchemy.engine import Engine
            from sqlalchemy import event as _sa_event
            @_sa_event.listens_for(Engine, "connect")
            def _enable_sqlite_wal(dbapi_connection, _record):
                import sqlite3
                if isinstance(dbapi_connection, sqlite3.Connection):
                    cur = dbapi_connection.cursor()
                    cur.execute("PRAGMA journal_mode=WAL")
                    cur.execute("PRAGMA busy_timeout=5000")
                    cur.close()

            # 第一步：创建所有数据库表 (解决 no such table 报错)
            # MySQL 下 create_all() 可能因重复索引 (1061) 或并发 DDL (1684) 失败，
            # 这些都是已存在 schema 的无害冲突，降级为警告即可。
            try:
                db.create_all()
            except Exception as e:
                err_msg = str(e)
                if 'Duplicate key name' in err_msg or 'concurrent DDL' in err_msg:
                    global_logger.warning(f"[DB] create_all() 跳过已存在的 schema 对象: {e}")
                else:
                    raise

            # 第一步·五：崩溃恢复 — API 进程不碰任务，避免误伤独立 worker；
            # worker 进程回收自己遗留的 running/queued 任务。
            recover_crash_state(recover_tasks=is_queue_worker)

            # 第二步：启动兼容钩子；模板库与参数面单库默认保持空白
            init_builtin_templates(app)
            ensure_cloud_runtime_node(app)

            # 第二步·A：为活跃 GPU 确保执行槽位存在（Atelier 能力目录依赖）
            try:
                from src.services.execution.execution_slot_service import ExecutionSlotService
                ExecutionSlotService.ensure_active_slots()
            except Exception as e:
                global_logger.warning(f"⚠️ 执行槽位初始化失败: {e}")

            # 第二步·A：兼容旧钩子；不再播种内置参数面单
            try:
                from src.services.param_schema_service import ParamSchemaService
                ParamSchemaService.create_builtin_schemas()
            except Exception as e:
                global_logger.warning(f"⚠️ 内置参数面单初始化失败: {e}")

            # 第二步·B：把数据库里的参数单注入 plugin 仓储（作为动态数据源节点）
            try:
                from src.infrastructure.dynamic_plugin_loader import refresh_all_param_schemas
                count = refresh_all_param_schemas()
                global_logger.info(f"🧩 参数单节点已注入 plugin 仓储 | count={count}")
            except Exception as e:
                global_logger.warning(f"⚠️ 参数单节点注入失败: {e}")

            # 第三步：数据库准备就绪后，再启动异构引擎雷达！
            if not is_queue_worker:
                GPUWatchdog.start(app)

            # 第三步·A：Suli 导演包收件箱自动回执（视频快通道，零 LLM 成本；
            # 文本链 story/seg 保持手动）。SULI_AUTOWATCH=0 可关。
            if not is_queue_worker:
                try:
                    from src.services.suli_autowatch import SuliAutowatch
                    SuliAutowatch.start(app)
                except Exception as e:
                    global_logger.warning(f"⚠️ Suli 自动回执启动失败（不影响主流程）: {e}")

    # 4. 注册应用关闭时停止队列与心跳
    atexit.register(lambda: extensions.task_queue.shutdown(wait=False))
    atexit.register(lambda: GPUWatchdog.stop())
    try:
        from src.services.suli_autowatch import SuliAutowatch
        atexit.register(lambda: SuliAutowatch.stop())
    except Exception:
        pass

    return app


def _init_plugin_system(app):
    """初始化插件系统"""
    try:
        plugin_repository = get_plugin_repository()
        plugin_loader = PluginLoader(plugin_repository)

        # 从插件目录加载插件（兼容宿主直跑与容器 /app 布局）。
        candidates = [
            Path(__file__).parent.parent.parent / 'plugins',
            Path('/app/plugins'),
            Path.cwd() / 'app' / 'plugins',
            Path.cwd() / 'plugins',
        ]
        plugins_dir = next((p for p in candidates if p.exists()), candidates[0])
        loaded = plugin_loader.load_plugins_from_directory(plugins_dir)

        # 本地私有插件目录（local-modules/plugins 挂载到 /app/local-plugins）：
        # 存在即加载，无开关；不存在时行为与公开版完全一致。
        local_candidates = [
            Path('/app/local-plugins'),
            Path.cwd() / 'local-modules' / 'plugins',
        ]
        local_dir = next((p for p in local_candidates if p.is_dir()), None)
        if local_dir and local_dir != plugins_dir:
            loaded += plugin_loader.load_plugins_from_directory(local_dir)
            print(f"[PluginSystem] 本地插件目录已加载: {local_dir} | 累计 {len(loaded)} 个插件")

        print(f"[PluginSystem] 插件系统已初始化 | 已加载 {len(loaded)} 个插件")

    except Exception as e:
        print(f"[PluginSystem] 插件系统初始化失败: {e}")
        import traceback
        traceback.print_exc()