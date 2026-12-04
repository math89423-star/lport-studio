# backend/app/api/core/task_history/__init__.py
"""
任务历史记录 API 模块

拆分自原 task_history.py，按功能职责组织：
- list_query: 列表查询路由
- crud: 单项CRUD操作路由
- export: 批量导出路由
- legacy: 兼容旧接口的归档功能
"""

from flask import Blueprint
from .list_query import list_library
from .task_history_crud import get_library_item, update_library_item, delete_library_item, restore_library_item
from .task_history_export import batch_export
from .task_history_legacy import archive_generation, list_archives, export_package

library_bp = Blueprint('library', __name__)

# 列表查询
library_bp.add_url_rule('/', 'list_library', list_library, methods=['GET'])

# CRUD 操作
library_bp.add_url_rule('/<task_id>', 'get_library_item', get_library_item, methods=['GET'])
library_bp.add_url_rule('/<task_id>', 'update_library_item', update_library_item, methods=['PATCH'])
library_bp.add_url_rule('/<task_id>', 'delete_library_item', delete_library_item, methods=['DELETE'])
library_bp.add_url_rule('/<task_id>/restore', 'restore_library_item', restore_library_item, methods=['POST'])

# 批量导出
library_bp.add_url_rule('/batch-export', 'batch_export', batch_export, methods=['POST'])

# 旧归档路由待下线 (G3 deprecation 标记：仅加注释，不删路由)
# 兼容旧接口
library_bp.add_url_rule('/archive/<task_id>', 'archive_generation', archive_generation, methods=['POST', 'OPTIONS'])
library_bp.add_url_rule('/list', 'list_archives', list_archives, methods=['GET'])
library_bp.add_url_rule('/export/<task_id>', 'export_package', export_package, methods=['GET'])
