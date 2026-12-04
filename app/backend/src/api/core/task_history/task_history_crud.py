from src.services.execution.task_history_service import TaskHistoryService
# backend/app/api/core/task_history/crud.py
"""
历史记录 CRUD 操作路由
"""

import json
import os
from src.api.api_response import ok, fail, not_found, bad_request
from flask import request, jsonify

from src.core.config import Config
from src.utils.logger import global_logger as logger
from ._params import normalize_params, parse_tags


def get_library_item(task_id):
    """获取单个历史记录详情"""
    try:
        task = TaskHistoryService.get_by_id(task_id)
        if not task or task.is_deleted:
            return jsonify({'error': '记录不存在'}), 404

        param_sheet = normalize_params(task.params)

        tags = []
        try:
            if task.tags:
                tags = json.loads(task.tags) if isinstance(task.tags, str) else task.tags
                if isinstance(tags, str):
                    tags = [s.strip() for s in tags.split(',') if s.strip()]
        except Exception:
            if task.tags:
                tags = [s.strip() for s in str(task.tags).split(',') if s.strip()]

        workflow_json = None
        try:
            if task.workflow_data:
                workflow_json = json.loads(task.workflow_data) if isinstance(task.workflow_data, str) else task.workflow_data
        except Exception:
            pass

        template_id = param_sheet.get('template_id')
        template_info = None
        if template_id:
            tpl = TaskHistoryService.get_template_by_id(template_id)
            if tpl:
                exposed = []
                try:
                    exposed = tpl.get_visible_params() if hasattr(tpl, 'get_visible_params') else (
                        json.loads(tpl.exposed_params) if isinstance(tpl.exposed_params, str) else tpl.exposed_params or []
                    )
                except Exception:
                    pass
                template_info = {
                    'id': tpl.id,
                    'name': tpl.name,
                    'category': tpl.category,
                    'icon': tpl.icon,
                    'exposed_params': exposed,
                }

        return jsonify({
            'id': task.id,
            'image_url': task.image_url,
            'thumbnail_url': task.thumbnail_url or task.image_url,
            'params': param_sheet,
            'template_info': template_info,
            'workflow_json': workflow_json,
            'task_type': task.task_type,
            'status': task.status,
            'tags': tags,
            'rating': task.user_rating,
            'notes': task.notes,
            'is_favorite': task.is_favorite,
            'created_at': task.created_at.isoformat() + 'Z' if task.created_at else None,
            'display_name': task.display_name or task.id,
            'generation_time': task.execution_time_ms
        }), 200

    except Exception as e:
        logger.error(f"获取历史记录详情失败: {str(e)}")
        return jsonify({'error': str(e)}), 500


def update_library_item(task_id):
    """更新历史记录（收藏、评分、标签、备注）"""
    try:
        task = TaskHistoryService.get_by_id(task_id)
        if not task or task.is_deleted:
            return jsonify({'error': '记录不存在'}), 404

        data = request.get_json() or {}

        if 'is_favorite' in data:
            task.is_favorite = bool(data['is_favorite'])

        if 'rating' in data:
            rating = int(data['rating'])
            if 0 <= rating <= 5:
                task.user_rating = rating

        if 'tags' in data:
            tags = data['tags']
            if isinstance(tags, list):
                task.tags = json.dumps(tags, ensure_ascii=False)
            else:
                task.tags = tags

        if 'notes' in data:
            task.notes = data['notes']

        if 'display_name' in data:
            name = str(data['display_name']).strip()
            if name:
                task.display_name = name[:200]

        TaskHistoryService.save()

        return jsonify({
            'message': 'success',
            'data': {
                'id': task.id,
                'is_favorite': task.is_favorite,
                'rating': task.user_rating,
                'tags': parse_tags(task.tags),
                'notes': task.notes
            }
        }), 200

    except Exception as e:
        TaskHistoryService.rollback()
        logger.error(f"更新历史记录失败: {str(e)}")
        return jsonify({'error': str(e)}), 500


def delete_library_item(task_id):
    """删除历史记录（软删除 + 物理删除本地图片）"""
    try:
        task = TaskHistoryService.get_by_id(task_id)
        if not task:
            return jsonify({'error': '记录不存在'}), 404

        _delete_physical_files(task)

        task.is_deleted = True
        TaskHistoryService.save()

        return jsonify({'message': 'success'}), 200

    except Exception as e:
        TaskHistoryService.rollback()
        logger.error(f"删除历史记录失败: {str(e)}")
        return jsonify({'error': str(e)}), 500


def _delete_physical_files(task):
    """删除与任务关联的本地图片文件"""
    files_to_delete = []

    # 1. image_url（可能逗号分隔多图）
    if task.image_url:
        for url in task.image_url.split(','):
            url = url.strip()
            if url.startswith('/api/generate/image/'):
                filename = url.replace('/api/generate/image/', '')
                files_to_delete.append(os.path.join(Config.OUTPUT_DIR, filename))

    # 2. thumbnail_url
    if task.thumbnail_url:
        url = task.thumbnail_url.strip()
        if url.startswith('/api/generate/image/'):
            filename = url.replace('/api/generate/image/', '')
            thumb_path = os.path.join(Config.OUTPUT_DIR, filename)
            if thumb_path not in files_to_delete:
                files_to_delete.append(thumb_path)

    # 3. output_data 中的图片引用
    if task.output_data:
        try:
            data = json.loads(task.output_data) if isinstance(task.output_data, str) else task.output_data
            images = data.get('images', []) if isinstance(data, dict) else []
            for img_url in images:
                if isinstance(img_url, str) and img_url.startswith('/api/generate/image/'):
                    filename = img_url.replace('/api/generate/image/', '')
                    path = os.path.join(Config.OUTPUT_DIR, filename)
                    if path not in files_to_delete:
                        files_to_delete.append(path)
        except Exception:
            pass

    # 4. 临时上传图片
    if task.uploaded_image_path and os.path.exists(task.uploaded_image_path):
        files_to_delete.append(task.uploaded_image_path)

    # 执行删除
    deleted = 0
    for filepath in files_to_delete:
        try:
            if os.path.exists(filepath):
                os.remove(filepath)
                deleted += 1
                logger.info(f"🗑️ 已删除本地文件: {filepath}")
        except Exception as e:
            logger.warning(f"⚠️ 删除本地文件失败 ({filepath}): {e}")

    if deleted > 0:
        logger.info(f"🗑️ 任务 #{task.id} 共删除 {deleted} 个本地文件")


def restore_library_item(task_id):
    """还原历史记录到 CREATIVE 页面"""
    try:
        task = TaskHistoryService.get_by_id(task_id)
        if not task or task.is_deleted:
            return jsonify({'error': '记录不存在'}), 404

        params = {}
        try:
            if task.params:
                params = json.loads(task.params) if isinstance(task.params, str) else task.params
        except Exception:
            pass

        workflow_json = None
        try:
            if task.workflow_data:
                workflow_json = json.loads(task.workflow_data) if isinstance(task.workflow_data, str) else task.workflow_data
        except Exception:
            pass

        template_id = params.get('template_id')
        template_name = params.get('template_name')

        template_info = None
        if template_id:
            template = TaskHistoryService.get_template_by_id(template_id)
            if template:
                template_info = {
                    'id': template.id,
                    'name': template.name,
                    'category': template.category,
                    'icon': template.icon,
                    'exposed_params': json.loads(template.exposed_params) if isinstance(template.exposed_params, str) else template.exposed_params
                }

        return jsonify({
            'success': True,
            'data': {
                'task_type': task.task_type,
                'engine_type': task.engine_type,
                'params': params,
                'workflow_json': workflow_json,
                'prompt': task.prompt,
                'negative_prompt': task.negative_prompt,
                'template_id': template_id,
                'template_name': template_name,
                'template_info': template_info
            }
        }), 200

    except Exception as e:
        logger.error(f"还原历史记录失败: {str(e)}")
        return jsonify({'error': str(e)}), 500
