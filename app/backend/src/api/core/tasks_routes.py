"""任务 API（DDD 风格）

使用应用层服务的任务管理 API。
采用 DDD 架构，提供任务的创建、查询、状态管理等功能。
"""
import uuid
from flask import Blueprint, jsonify, request

from src.api.api_response import ok, fail, not_found, bad_request
from src.core.container import container
from src.application.dto import CreateTaskDTO, TaskQueryDTO, UpdateTaskStatusDTO
from src.utils.logger import global_logger as logger

# 任务 API Blueprint
tasks_bp = Blueprint('tasks_ddd', __name__)


@tasks_bp.route('/', methods=['POST'])
def create_task():
    """创建任务（DDD 风格）"""
    request_id = str(uuid.uuid4())
    logger.info(f"📥 [API] 收到创建任务请求: request_id={request_id}")

    try:
        data = request.get_json()
        logger.debug(f"[API] 请求参数: task_type={data.get('task_type')}, engine_type={data.get('engine_type')}, request_id={request_id}")

        # 构建 DTO
        dto = CreateTaskDTO(
            task_type=data.get('task_type'),
            engine_type=data.get('engine_type'),
            original_prompt=data.get('original_prompt'),
            prompt=data.get('prompt'),
            negative_prompt=data.get('negative_prompt'),
            workflow_data=data.get('workflow_data'),
            extra_params=data.get('extra_params'),
            gpu_id=data.get('gpu_id'),
            source_intent_id=data.get('source_intent_id'),
            checkpoint_name=data.get('checkpoint_name'),
            loras_used=data.get('loras_used'),
            preset_id=data.get('preset_id'),
            uploaded_image_path=data.get('uploaded_image_path'),
        )

        # 调用应用服务
        use_case = container.create_task_use_case
        result = use_case.execute(dto)

        logger.info(f"✅ [API] 任务创建成功: task_id={result.id}, request_id={request_id}")

        # 返回响应
        return jsonify({
            'success': True,
            'data': {
                'id': result.id,
                'task_type': result.task_type,
                'engine_type': result.engine_type,
                'status': result.status,
                'original_prompt': result.original_prompt,
                'gpu_id': result.gpu_id,
                'created_at': result.created_at.isoformat() if result.created_at else None,
            }
        }), 201

    except ValueError as e:
        logger.warning(f"⚠️ [API] 参数错误: {str(e)}, request_id={request_id}")
        return bad_request(str(e))
    except Exception as e:
        logger.error(f"❌ [API] 服务器错误: {str(e)}, request_id={request_id}", exc_info=True)
        return fail('服务器内部错误')


@tasks_bp.route('/<task_id>', methods=['GET'])
def get_task(task_id):
    """获取任务详情（DDD 风格）"""
    request_id = str(uuid.uuid4())
    logger.info(f"📥 [API] 获取任务详情: task_id={task_id}, request_id={request_id}")

    try:
        # 调用应用服务
        use_case = container.get_task_use_case
        result = use_case.execute(task_id)

        if result is None:
            logger.warning(f"⚠️ [API] 任务不存在: task_id={task_id}, request_id={request_id}")
            return not_found('任务不存在')

        logger.debug(f"[API] 任务查询成功: task_id={task_id}, status={result.status}, request_id={request_id}")

        # 返回响应
        return jsonify({
            'success': True,
            'data': {
                'id': result.id,
                'task_type': result.task_type,
                'engine_type': result.engine_type,
                'status': result.status,
                'original_prompt': result.original_prompt,
                'prompt': result.prompt,
                'negative_prompt': result.negative_prompt,
                'image_url': result.image_url,
                'thumbnail_url': result.thumbnail_url,
                'output_data': result.output_data,
                'error_message': result.error_message,
                'gpu_id': result.gpu_id,
                'healing_attempts': result.healing_attempts,
                'token_used': result.token_used,
                'execution_time_ms': result.execution_time_ms,
                'created_at': result.created_at.isoformat() if result.created_at else None,
                'started_at': result.started_at.isoformat() if result.started_at else None,
                'completed_at': result.completed_at.isoformat() if result.completed_at else None,
                'is_favorite': result.is_favorite,
                'user_rating': result.user_rating,
                'notes': result.notes,
            }
        }), 200

    except Exception as e:
        logger.error(f"❌ [API] 获取任务失败: task_id={task_id}, error={str(e)}, request_id={request_id}", exc_info=True)
        return fail('服务器内部错误')


@tasks_bp.route('/', methods=['GET'])
def query_tasks():
    """查询任务列表（DDD 风格）"""
    request_id = str(uuid.uuid4())
    logger.info(f"📥 [API] 查询任务列表: request_id={request_id}")

    try:
        # 构建查询 DTO
        query_dto = TaskQueryDTO(
            status=request.args.get('status'),
            engine_type=request.args.get('engine_type'),
            gpu_id=request.args.get('gpu_id', type=int),
            source_intent_id=request.args.get('source_intent_id'),
            limit=request.args.get('limit', 100, type=int),
        )

        logger.debug(f"[API] 查询条件: status={query_dto.status}, limit={query_dto.limit}, request_id={request_id}")

        # 调用应用服务
        use_case = container.get_task_use_case
        results = use_case.execute_query(query_dto)

        logger.info(f"✅ [API] 任务查询成功: count={len(results)}, request_id={request_id}")

        # 返回响应
        return jsonify({
            'success': True,
            'data': [
                {
                    'id': r.id,
                    'task_type': r.task_type,
                    'engine_type': r.engine_type,
                    'status': r.status,
                    'original_prompt': r.original_prompt,
                    'image_url': r.image_url,
                    'thumbnail_url': r.thumbnail_url,
                    'gpu_id': r.gpu_id,
                    'error_message': r.error_message,
                    'execution_time_ms': r.execution_time_ms,
                    'created_at': r.created_at.isoformat() if r.created_at else None,
                    'started_at': r.started_at.isoformat() if r.started_at else None,
                    'completed_at': r.completed_at.isoformat() if r.completed_at else None,
                }
                for r in results
            ],
            'total': len(results),
        }), 200

    except Exception as e:
        logger.error(f"❌ [API] 查询任务失败: error={str(e)}, request_id={request_id}", exc_info=True)
        return fail('服务器内部错误')
