from src.services.execution.task_history_service import TaskHistoryService
# backend/app/api/core/task_history/list_query.py
"""
历史记录列表查询路由
"""

import json
from datetime import datetime
from flask import request, jsonify
from sqlalchemy import or_, func

from src.models.task_log import TaskLog
from src.utils.logger import global_logger as logger
from ._params import normalize_params, parse_tags, derive_kind


# 素材库归档行：由文件扫描 / 方案包跑批入库（投流素材库、广告引流素材库），
# 不是生图页产出 —— scope=generate 时整类排除，归档类素材不在生图页展示。
ARCHIVE_TAGS = ('投流素材库', '广告引流素材库')
ARCHIVE_URL_PREFIX = '/api/touliu/file/'


def apply_scope(query, scope):
    """scope=generate: 只要生图产出（排除素材库归档行）；其余取值不改查询。"""
    if scope != 'generate':
        return query
    archive = [TaskLog.tags.like(f'%{tag}%') for tag in ARCHIVE_TAGS]
    archive += [
        func.coalesce(col, '').like(f'{ARCHIVE_URL_PREFIX}%')
        for col in (TaskLog.image_url, TaskLog.thumbnail_url)
    ]
    return query.filter(~or_(*archive))


def list_library():
    """
    获取历史记录列表（支持分页、筛选、排序）

    Query 参数:
    - page: 页码 (默认 1)
    - page_size: 每页数量 (默认 20)
    - search: 搜索关键词（搜索 prompt）
    - is_favorite: 是否只看收藏
    - rating: 最低评分
    - date_from: 开始日期 (ISO 格式)
    - date_to: 结束日期 (ISO 格式)
    - sort_by: 排序字段 (date/rating/generation_time)
    - sort_order: 排序顺序 (asc/desc)
    - kind: video | image（按输出与标签判类）
    - scope: generate = 只要生图产出（排除投流/广告素材归档行）
    """
    try:
        page = request.args.get('page', 1, type=int)
        page_size = request.args.get('page_size', 10, type=int)
        search = request.args.get('search', '').strip()
        is_favorite = request.args.get('is_favorite', type=lambda v: v.lower() == 'true')
        rating = request.args.get('rating', type=int)
        date_from = request.args.get('date_from')
        date_to = request.args.get('date_to')
        sort_by = request.args.get('sort_by', 'date')
        sort_order = request.args.get('sort_order', 'desc')
        tags_filter = request.args.getlist('tags')  # 多值参数：?tags=a&tags=b
        kind_filter = (request.args.get('kind') or '').strip()  # video | image
        scope = (request.args.get('scope') or '').strip()  # generate | ''

        query = TaskHistoryService.query_active()

        # 排除已取消和失败的任务（防御纵深：状态机已尝试删除，此处为兜底）
        query = query.filter(~TaskLog.status.in_(['cancelled', 'failed']))

        # 生图素材库口径：素材库归档行不算生图产出
        query = apply_scope(query, scope)

        if search:
            query = query.filter(
                or_(
                    TaskLog.prompt.ilike(f'%{search}%'),
                    TaskLog.tags.ilike(f'%{search}%')
                )
            )

        if is_favorite is not None:
            query = query.filter(TaskLog.is_favorite == is_favorite)

        if tags_filter:
            # tags 字段混存 JSON 数组与逗号串两种格式，都要命中
            for tag in tags_filter:
                query = query.filter(or_(
                    TaskLog.tags.like(f'%"{tag}"%'),
                    TaskLog.tags.like(f'{tag},%'),
                    TaskLog.tags.like(f'%,{tag},%'),
                    TaskLog.tags.like(f'%,{tag}'),
                    TaskLog.tags == tag,
                ))

        if kind_filter in ('video', 'image'):
            # 与 Anime 侧 traffic 扫描口径一致：后缀判视频，gif 归 image
            url_video = []
            for col in (TaskLog.image_url, TaskLog.thumbnail_url):
                for ext in ('.mp4', '.mov', '.webm', '.mkv'):
                    url_video.append(func.lower(func.coalesce(col, '')).like(f'%{ext}'))
            match = or_(TaskLog.tags.like('%视频资源%'), *url_video)
            query = query.filter(match if kind_filter == 'video' else ~match)

        if rating is not None:
            query = query.filter(TaskLog.user_rating >= rating)

        if date_from:
            try:
                date_from_obj = datetime.fromisoformat(date_from.replace('Z', '+00:00'))
                query = query.filter(TaskLog.created_at >= date_from_obj)
            except Exception:
                pass

        if date_to:
            try:
                date_to_obj = datetime.fromisoformat(date_to.replace('Z', '+00:00'))
                query = query.filter(TaskLog.created_at <= date_to_obj)
            except Exception:
                pass

        if sort_by == 'rating':
            order_col = TaskLog.user_rating
        elif sort_by == 'generation_time':
            order_col = TaskLog.execution_time_ms
        else:
            order_col = TaskLog.created_at

        if sort_order == 'asc':
            query = query.order_by(order_col.asc())
        else:
            query = query.order_by(order_col.desc())

        total = query.count()
        items = query.offset((page - 1) * page_size).limit(page_size).all()

        # 收集所有已有标签及其计数（用于筛选面板；与列表同口径）
        all_tags_counter = {}
        all_tagged = apply_scope(TaskHistoryService.query_tagged(), scope).all()
        for t in all_tagged:
            for tag in parse_tags(t.tags):
                all_tags_counter[tag] = all_tags_counter.get(tag, 0) + 1
        # 按 count 降序；同级按 name 字母序
        all_tags = [{"name": k, "count": v} for k, v in sorted(all_tags_counter.items(), key=lambda x: (-x[1], x[0]))]

        stats_query = apply_scope(TaskHistoryService.query_active(), scope)
        stats = {
            'total': stats_query.count(),
            'favorites': stats_query.filter(TaskLog.is_favorite == True).count(),
            'avg_rating': stats_query.with_entities(func.avg(TaskLog.user_rating)).filter(
                TaskLog.user_rating > 0
            ).scalar() or 0.0,
            'total_time': stats_query.with_entities(func.sum(TaskLog.execution_time_ms)).filter(
                TaskLog.execution_time_ms.isnot(None)
            ).scalar() or 0
        }

        # 批量加载 GPU 实例名称
        gpu_map = {}
        gpu_ids_in_page = {task.gpu_id for task in items if task.gpu_id and task.gpu_id != -1}
        if gpu_ids_in_page:
            from src.models.config_model import GPUConfig
            gpus = TaskHistoryService.get_gpus_by_ids(gpu_ids_in_page)
            gpu_map = {g.id: g.name for g in gpus}

        # 批量加载模版信息
        template_ids = set()
        for task in items:
            ps = normalize_params(task.params)
            tid = ps.get('template_id')
            if tid:
                template_ids.add(tid)

        template_map = {}
        if template_ids:
            from src.models.workflow_template import WorkflowTemplate
            templates = TaskHistoryService.get_templates_by_ids(template_ids)
            for tpl in templates:
                exposed = []
                try:
                    raw = tpl.get_visible_params() if hasattr(tpl, 'get_visible_params') else (
                        json.loads(tpl.exposed_params) if isinstance(tpl.exposed_params, str) else tpl.exposed_params or []
                    )
                    exposed = raw
                except Exception:
                    pass
                template_map[tpl.id] = {
                    'id': tpl.id,
                    'name': tpl.name,
                    'category': tpl.category,
                    'icon': tpl.icon,
                    'exposed_params': exposed,
                }

        result_items = []
        for task in items:
            param_sheet = normalize_params(task.params)

            tags = parse_tags(task.tags)
            kind = derive_kind(task.tags, task.image_url, task.thumbnail_url)
            video_url = None
            if kind == 'video':
                try:
                    od = json.loads(task.output_data) if isinstance(task.output_data, str) else (task.output_data or {})
                    v = (od or {}).get('video')
                    if v:
                        video_url = v if str(v).startswith(('http', '/api/')) else f'/api/touliu/file/{v}'
                except Exception:
                    video_url = None

            workflow_json = None
            try:
                if task.workflow_data:
                    workflow_json = json.loads(task.workflow_data) if isinstance(task.workflow_data, str) else task.workflow_data
            except Exception:
                pass

            template_id = param_sheet.get('template_id')
            result_items.append({
                'id': task.id,
                'image_url': task.image_url,
                'thumbnail_url': task.thumbnail_url or task.image_url,
                'params': param_sheet,
                'workflow_json': workflow_json,
                'template_id': template_id,
                'template_name': param_sheet.get('template_name'),
                'template_info': template_map.get(template_id),
                'task_type': task.task_type,
                'status': task.status,
                'gpu_name': gpu_map.get(task.gpu_id) if task.gpu_id and task.gpu_id != -1 else "AUTO",
                'tags': tags,
                'kind': kind,
                'video_url': video_url,
                'rating': task.user_rating,
                'notes': task.notes,
                'is_favorite': task.is_favorite,
                'created_at': task.created_at.isoformat() + 'Z' if task.created_at else None,
                'completed_at': task.completed_at.isoformat() + 'Z' if task.completed_at else None,
                'generation_time': task.execution_time_ms,
                'display_name': task.display_name or task.id,
            })

        return jsonify({
            'items': result_items,
            'all_tags': all_tags,
            'total': total,
            'page': page,
            'page_size': page_size,
            'stats': {
                'total': stats['total'],
                'favorites': stats['favorites'],
                'avgRating': round(float(stats['avg_rating']), 1),
                'totalTime': int(stats['total_time'] / 1000) if stats['total_time'] else 0
            }
        }), 200

    except Exception as e:
        logger.error(f"获取历史记录失败: {str(e)}")
        return jsonify({'error': str(e)}), 500
