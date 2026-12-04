# backend/app/api/core/task_generation/__init__.py
"""
任务生成 API 模块

拆分自原 task_generation.py，按功能职责组织：
- submit: 通用任务提交
- status: 任务状态查询
- history: 历史记录与评分
- image: 图片资源
- cloud: 云端图像生成
"""

from flask import Blueprint
from .task_gen_submit import submit_task, preprocess_image, stop_task
from .task_gen_status import stream_task_status, get_status, get_task_status
from .task_gen_history import get_history, rate_task
from .task_gen_image import get_image, delete_image
from .task_gen_cloud import generate_cloud_image, generate_cloud_image_edit

generate_bp = Blueprint('generate', __name__)

# 通用任务提交
generate_bp.add_url_rule('/submit', 'submit_task', submit_task, methods=['POST', 'OPTIONS'])
generate_bp.add_url_rule('/preprocess', 'preprocess_image', preprocess_image, methods=['POST', 'OPTIONS'])
generate_bp.add_url_rule('/stop/<task_id>', 'stop_task', stop_task, methods=['POST', 'OPTIONS'])

# 任务状态查询
generate_bp.add_url_rule('/stream/<task_id>', 'stream_task_status', stream_task_status, methods=['GET'])
generate_bp.add_url_rule('/status/<task_id>', 'get_status', get_status, methods=['GET'])
generate_bp.add_url_rule('/task/<task_id>/status', 'get_task_status', get_task_status, methods=['GET'])

# 历史记录与评分
generate_bp.add_url_rule('/history', 'get_history', get_history, methods=['GET', 'OPTIONS'])
generate_bp.add_url_rule('/rate/<task_id>', 'rate_task', rate_task, methods=['POST'])

# 图片资源
generate_bp.add_url_rule('/image/<path:filename>', 'get_image', get_image, methods=['GET'])
generate_bp.add_url_rule('/image/<path:filename>', 'delete_image', delete_image, methods=['DELETE', 'OPTIONS'])

# 云端图像生成
generate_bp.add_url_rule('/cloud-image', 'generate_cloud_image', generate_cloud_image, methods=['POST', 'OPTIONS'])
generate_bp.add_url_rule('/cloud-image-edit', 'generate_cloud_image_edit', generate_cloud_image_edit, methods=['POST', 'OPTIONS'])
