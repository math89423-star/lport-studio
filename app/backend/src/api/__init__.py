# backend/app/api/__init__.py

from flask import Blueprint, jsonify
from src.core.config import Config
from .core.task_generation import generate_bp
from .core.templates.template_common import settings_bp as templates_settings_bp
from .core.templates.template_crud import crud_bp as templates_crud_bp
from .core.templates.template_cloud import cloud_bp as templates_cloud_bp
from .core.templates.template_scan import scan_bp as templates_scan_bp
from .core.templates.template_params import params_bp as templates_params_bp
from .core.templates.template_assets import assets_bp as templates_assets_bp
from .core.task_history import library_bp
from .core.copilot_routes import copilot_bp
from .core.presets import presets_bp
from .core.param_schemas import param_schemas_bp
from .core.tasks_routes import tasks_bp as tasks_ddd_bp
from .core.workflows_routes import workflows_bp as workflows_ddd_bp
from .system.assets import assets_bp
from .system.gpu_nodes import gpu_nodes_bp as gpu_nodes_ddd_bp
from .system.telemetry import telemetry_bp
from .system.probes import probes_bp
from .system.gpus import gpus_bp
from .system.asset_metadata import bp as asset_metadata_bp
from .system.health import health_bp
from .system.logs import logs_bp
try:
    from .system.directory_selector import directory_selector_bp
except ImportError:
    directory_selector_bp = None
from .settings.settings_gpu import settings_gpu_bp
from .settings.settings_llm import settings_llm_bp
from .settings.settings_vlm import settings_vlm_bp
from .settings.settings_cloud_engine import settings_cloud_engine_bp
from .settings.settings_search import settings_search_bp
from .settings.settings_resources import settings_resources_bp
from .core.pipeline_routes import pipeline_bp
from .core.mask_routes import mask_bp
from .core.workflow_runs import workflow_runs_bp
from .core.anima_assets import anima_assets_bp
from .core.character_resolution_api import character_resolution_bp
from .core.static_review_routes import static_review_bp
from .core.touliu_routes import touliu_bp
from .core.a2a_routes import bp as a2a_bp
from .execution import execution_bp
from .steward import steward_bp

def register_blueprints(app):
    # 核心功能
    app.register_blueprint(generate_bp, url_prefix='/api/generate')
    app.register_blueprint(templates_settings_bp, url_prefix='/api/templates')
    app.register_blueprint(templates_crud_bp, url_prefix='/api/templates')
    app.register_blueprint(templates_cloud_bp, url_prefix='/api/templates')
    app.register_blueprint(templates_scan_bp, url_prefix='/api/templates')
    app.register_blueprint(templates_params_bp, url_prefix='/api/templates')
    app.register_blueprint(templates_assets_bp, url_prefix='/api/templates')
    app.register_blueprint(library_bp, url_prefix='/api/library')
    app.register_blueprint(copilot_bp, url_prefix='/api/copilot')
    app.register_blueprint(presets_bp, url_prefix='/api/presets')
    app.register_blueprint(param_schemas_bp)  # 参数面单 API（已在 blueprint 中定义 url_prefix）
    app.register_blueprint(tasks_ddd_bp, url_prefix='/api/tasks')  # DDD 风格任务 API
    app.register_blueprint(workflows_ddd_bp, url_prefix='/api/workflows')  # DDD 风格工作流 API
    app.register_blueprint(gpu_nodes_ddd_bp)  # DDD 风格 GPU 节点 API（已在 blueprint 中定义 url_prefix）
    app.register_blueprint(pipeline_bp)  # 管线 API（已在 blueprint 中定义 url_prefix）
    app.register_blueprint(mask_bp)     # 遮罩生成 API（已在 blueprint 中定义 url_prefix）
    app.register_blueprint(workflow_runs_bp)  # 工作流执行状态 API（已在 blueprint 中定义 url_prefix）
    app.register_blueprint(anima_assets_bp, url_prefix='/api')  # Anima 外部词典静态资源
    app.register_blueprint(character_resolution_bp, url_prefix='/api')  # C4 角色解析交互 API
    app.register_blueprint(static_review_bp)  # Phase A 静态审查 API
    app.register_blueprint(touliu_bp)  # 投流一键运行: 方案包->提示词/mp4（已在 blueprint 中定义 url_prefix）
    app.register_blueprint(execution_bp)  # Atelier 执行契约（/api/execution）
    app.register_blueprint(a2a_bp, url_prefix='/api/a2a')  # Atelier ↔ L-Port A2A 制作工单
    app.register_blueprint(steward_bp, url_prefix='/api/steward')  # 资源管家（/api/steward）

    # 系统功能 - 注册两次以支持不同的 URL 前缀
    app.register_blueprint(assets_bp, url_prefix='/api/assets')
    app.register_blueprint(asset_metadata_bp)  # 已经在 blueprint 中定义了 url_prefix
    app.register_blueprint(telemetry_bp, url_prefix='/api/telemetry')
    app.register_blueprint(probes_bp, url_prefix='/api/probes')  # 新的简短路径
    app.register_blueprint(gpus_bp, url_prefix='/api/system/gpus')
    if directory_selector_bp is not None:
        app.register_blueprint(directory_selector_bp, url_prefix='/api/system')
    app.register_blueprint(health_bp, url_prefix='/api')  # 健康检查端点
    app.register_blueprint(logs_bp, url_prefix='/api/system/logs')  # 系统日志查询

    # 系统功能 - 兼容旧的 /api/system 前缀
    from .system.assets import assets_bp as assets_bp_system
    from .system.telemetry import telemetry_bp as telemetry_bp_system
    from .system.probes import probes_bp as probes_bp_system
    app.register_blueprint(assets_bp_system, url_prefix='/api/system/assets', name='assets_system')
    app.register_blueprint(telemetry_bp_system, url_prefix='/api/system', name='telemetry_system')
    app.register_blueprint(probes_bp_system, url_prefix='/api/system/probes', name='probes_system')

    # 设置功能
    app.register_blueprint(settings_gpu_bp, url_prefix='/api/settings/gpu')
    app.register_blueprint(settings_llm_bp, url_prefix='/api/settings/llm')
    app.register_blueprint(settings_vlm_bp, url_prefix='/api/settings/vlm')
    app.register_blueprint(settings_cloud_engine_bp, url_prefix='/api/settings/cloud-engine')
    app.register_blueprint(settings_search_bp, url_prefix='/api/settings/search')
    app.register_blueprint(settings_resources_bp, url_prefix='/api/settings/resources')

    # 轻量模式探测（零数据库依赖，防止 GPU 表异常导致前端模式误判）
    @app.route('/api/system/mode')
    def system_mode():
        from src.infrastructure.deployment import get_deployment_context
        return jsonify({"app_mode": get_deployment_context().get_deployment_mode()})