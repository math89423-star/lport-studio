# backend/app/core/config.py
# 功能描述：
# 环境变量加载，动态双核引擎切换 (Desktop vs Server)

import os
from dotenv import load_dotenv

BASE_DIR = os.path.abspath(os.path.dirname(os.path.dirname(os.path.dirname(__file__))))
# 项目根目录 — BASE_DIR 自身就是项目根 (Docker 内为 /app，桌面为 .../app/backend)
PROJECT_ROOT = BASE_DIR
# .env 优先读桌面路径 (repo_root/config/backend.env)，容器内回退到 BASE_DIR 下
load_dotenv(os.path.join(BASE_DIR, '..', '..', 'config', 'backend.env'))

class Config:
    # ==========================================
    # 🚀 L-PORT 核心运行模式开关
    # ==========================================
    DEPLOYMENT_MODE = os.getenv('DEPLOYMENT_MODE') or os.getenv('APP_MODE', 'desktop').lower()

    SECRET_KEY = os.environ.get('SECRET_KEY') or 'your-super-secret-key-here'
    
    # ==========================================
    # 🗄️ 数据库物理隔离
    # ==========================================
    # 权威路径：app/backend/instance/{lport_desktop.db | lport_cluster.db}
    # 与 Flask 运行时的 instance_path 一致；迁移脚本统一走 migrations/_db_path.py
    _INSTANCE_DIR = os.path.join(BASE_DIR, 'instance')
    if DEPLOYMENT_MODE == 'desktop':
        # desktop 桌面版：使用独立的本地 SQLite
        default_db_path = os.path.join(_INSTANCE_DIR, 'lport_desktop.db')
        SQLALCHEMY_DATABASE_URI = (
            os.getenv('DESKTOP_DATABASE_URL') or
            f'sqlite:///{default_db_path}'
        )
    else:
        # server 生产版：连接 MySQL/Postgres 等企业级库
        default_db_path = os.path.join(_INSTANCE_DIR, 'lport_cluster.db')
        SQLALCHEMY_DATABASE_URI = (
            os.getenv('SERVER_DATABASE_URL') or
            f'sqlite:///{default_db_path}'
        )
        
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    # connect_args 按数据库类型分离：SQLite 需要 check_same_thread=False，
    # 而 MySQL/pymysql 不接受该参数
    _connect_args = {}
    if SQLALCHEMY_DATABASE_URI.startswith('sqlite'):
        _connect_args = {'check_same_thread': False}
    SQLALCHEMY_ENGINE_OPTIONS = {
        'connect_args': _connect_args,
        'pool_pre_ping': True,
    }
    
    # ==========================================
    # ⚙️ 算力与队列中间件隔离
    # ==========================================
    if DEPLOYMENT_MODE == 'server':
        # 企业模式：强制挂载外部 RabbitMQ/Redis 消息中间件
        CELERY_BROKER_URL = os.getenv('CELERY_BROKER_URL', 'amqp://localhost//')
        CELERY_RESULT_BACKEND = os.getenv('CELERY_RESULT_BACKEND', 'rpc://')
    else:
        # desktop 模式：彻底切断外部依赖，使用 Python 内置内存队列池 (Memory)
        CELERY_BROKER_URL = None
        CELERY_RESULT_BACKEND = None

    # ==========================================
    # 📁 路径与调度参数配置
    # ==========================================
    BASE_DIR = BASE_DIR
    INSTANCE_DIR = _INSTANCE_DIR  # 公开 instance 目录路径
    TEMPLATE_DIR = os.path.join(BASE_DIR, os.getenv('TEMPLATE_DIR', 'workflows_template'))
    OUTPUT_DIR = os.path.join(PROJECT_ROOT, 'data', 'outputs')
    DEFAULT_LOCAL_COMFYUI_URL = os.getenv('DEFAULT_COMFYUI_URL', 'http://127.0.0.1:8188')
    TEMP_DIR = os.path.join(PROJECT_ROOT, 'data', 'temp')
    UPLOAD_DIR = os.path.join(PROJECT_ROOT, 'data', 'uploads')

    # LLM 兜底配置 (增加 .strip() 彻底清除 .env 文件中等号两边的空格回车干扰)
    LLM_API_KEY = (os.environ.get('LLM_API_KEY') or '').strip()
    raw_url = (os.environ.get('LLM_BASE_URL') or 'https://api.openai.com/v1').strip()
    LLM_BASE_URL = raw_url if raw_url.startswith('http') else f'https://{raw_url}'
    LLM_MODEL_NAME = (os.environ.get('LLM_MODEL_NAME') or 'gpt-3.5-turbo').strip()

    # 上传文件大小限制 (50MB, 配合 nginx client_max_body_size)
    MAX_CONTENT_LENGTH = 50 * 1024 * 1024

    # 调度引擎配置
    TASK_QUEUE_WORKERS = int(os.environ.get('TASK_QUEUE_WORKERS', '4'))
    TASK_QUEUE_POLL_INTERVAL = float(os.environ.get('TASK_QUEUE_POLL_INTERVAL', '1.0'))
    GPU_PROBE_TIMEOUT = float(os.environ.get('GPU_PROBE_TIMEOUT', '3.0'))
    TASK_MAX_RETRIES = int(os.environ.get('TASK_MAX_RETRIES', '2'))

    # Atelier 执行面入站鉴权：未配置 key 时仅本地开发可用；生产在 .env 配置
    EXECUTION_API_KEY = (os.environ.get('LPORT_EXECUTION_API_KEY') or '').strip()
    EXECUTION_PROJECT_ID = (os.environ.get('LPORT_EXECUTION_PROJECT_ID') or 'default').strip()

    # Steward 资源管家：模型下载落盘根目录（Compose 把宿主 ComfyUI/models 挂到这里）
    STEWARD_MODEL_ROOT = (os.environ.get('LPORT_STEWARD_MODEL_ROOT') or '/comfyui-models').strip()
    STEWARD_MAX_DOWNLOAD_BYTES = int(os.environ.get('LPORT_STEWARD_MAX_DOWNLOAD_BYTES', str(20 * 1024 * 1024 * 1024)))
    STEWARD_LOG_PATH = (os.environ.get('LPORT_STEWARD_LOG_PATH') or os.path.join(BASE_DIR, 'logs', 'lport.log')).strip()

    # Steward 运行时：direct = 旧的 LLMService.chat_with_tools；dsh = DeepSeek Harness
    # 一会话一 dsh session，DSH 负责文件/命令/检索，Steward 工具经 MCP 桥接。
    STEWARD_RUNTIME = (os.environ.get('LPORT_STEWARD_RUNTIME') or 'dsh').strip().lower()
    STEWARD_DSH_BIN = (os.environ.get('LPORT_STEWARD_DSH_BIN') or '/opt/dsh/0.2.2-rc.5/bin/dsh').strip()
    STEWARD_DSH_HOME = (os.environ.get('LPORT_STEWARD_DSH_HOME') or os.path.join(BASE_DIR, 'data', 'dsh_home')).strip()
    STEWARD_DSH_PROFILE = (os.environ.get('LPORT_STEWARD_DSH_PROFILE') or 'lport').strip()
    STEWARD_DSH_TIMEOUT_S = int(os.environ.get('LPORT_STEWARD_DSH_TIMEOUT_S', '300'))
    STEWARD_DSH_UID = int(os.environ.get('LPORT_STEWARD_DSH_UID', '10001'))
    STEWARD_DSH_GID = int(os.environ.get('LPORT_STEWARD_DSH_GID', '10001'))
    STEWARD_WORKSPACE_ROOT = (
        os.environ.get('LPORT_STEWARD_WORKSPACE_ROOT')
        or os.path.join(BASE_DIR, 'data', 'steward_workspace')
    ).strip()
    STEWARD_SKILL_UPLOAD_ROOT = (
        os.environ.get('LPORT_STEWARD_SKILL_UPLOAD_ROOT')
        or os.path.join(BASE_DIR, 'data', 'steward_skill_uploads')
    ).strip()
    STEWARD_RUNTIME_SECRET = (
        os.environ.get('LPORT_STEWARD_RUNTIME_SECRET')
        or os.environ.get('SECRET_KEY')
        or 'lport-steward-runtime-local'
    ).strip()
    STEWARD_RUNTIME_INTERNAL_URL = (
        os.environ.get('LPORT_STEWARD_RUNTIME_INTERNAL_URL')
        or 'http://127.0.0.1:5000/api/steward/runtime'
    ).strip().rstrip('/')

    # 宿主侧 node daemon：容器无法直接创建/终止 Windows 进程，经此控制口转交。
    # token 为空时 start 动作会明确失败，stop/restart 回退到节点内的自定义路由。
    STEWARD_NODE_CONTROL_URL = (
        os.environ.get('LPORT_NODE_CONTROL_URL') or 'http://host.docker.internal:5055'
    ).strip().rstrip('/')
    STEWARD_NODE_CONTROL_TOKEN = (os.environ.get('LPORT_NODE_CONTROL_TOKEN') or '').strip()
    STEWARD_NODE_START_TIMEOUT_S = int(os.environ.get('LPORT_NODE_START_TIMEOUT_S', '125'))

    # 宿主 llama.cpp 服务：默认 8081，避开 L-Port 前端 8080。
    STEWARD_LLAMA_URL = (
        os.environ.get('LPORT_LLAMA_URL') or 'http://host.docker.internal:8081'
    ).strip().rstrip('/')
    STEWARD_LLAMA_START_TIMEOUT_S = int(os.environ.get('LPORT_LLAMA_START_TIMEOUT_S', '220'))

    # 公网可访问的基础 URL (供 LLM API 回读图片用)
    # 不配置时, 图片以 base64 data URI 传给 LLM (慢但无需公网可达)
    # 示例: https://my-domain.com 或 https://my-tunnel.ngrok.io
    PUBLIC_BASE_URL = (os.environ.get('PUBLIC_BASE_URL') or '').strip().rstrip('/') or None