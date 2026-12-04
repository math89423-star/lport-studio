# backend/app/core/init_templates.py
"""模板播种入口。

L-Port 已收缩为无头执行网关，模板库默认保持空白：
- 不再扫描 workflows_template 目录；
- 不再自动创建云端内置 WorkflowTemplate；
- 云端执行由 CloudRunner 直接消费请求参数，不依赖模板记录。
"""

from src.models.config_model import GPUConfig
from src.core.extensions import db
from src.utils.logger import global_logger


def init_builtin_templates(app):
    """保留启动钩子，但不再装载任何模板。"""
    global_logger.info("📭 内置模板自动装载已关闭：模板库保持空白")
    return


def ensure_cloud_runtime_node(app):
    """确保云端虚拟 GPU 节点存在；不再创建任何云端模板。"""
    with app.app_context():
        cloud_gpu = GPUConfig.query.filter_by(engine_type='cloud').first()
        if not cloud_gpu:
            cloud_gpu = GPUConfig(
                name='云端引擎',
                url='https://cloud-engine.virtual',
                engine_type='cloud',
                is_active=True,
                exclusive_mode=False,
                description='虚拟节点 — 云端 API 不需要物理 GPU',
            )
            db.session.add(cloud_gpu)
            db.session.commit()
            global_logger.info(f"☁️ 已创建云端虚拟 GPU 节点: {cloud_gpu.id}")
