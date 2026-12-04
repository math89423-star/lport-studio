"""任务仓储实现（基础设施层）"""
from typing import Optional, List
import json

from src.core.extensions import db
from src.domain.task import Task, TaskStatus, EngineType, TaskParams, TaskOutput, TaskError, AssetUsage
from src.domain.task.repositories import TaskRepository
from ..models.task_model import TaskModel
from src.utils.logger import global_logger as logger
from src.domain.shared.events import event_bus


class TaskRepositoryImpl(TaskRepository):
    """任务仓储实现

    使用 Data Mapper 模式，在领域实体和 ORM 模型之间转换。
    """

    def save(self, task: Task) -> None:
        """保存任务（新增或更新）"""
        logger.info(f"💾 [TaskRepo] 保存任务: task_id={task.id}, status={task.status.value}")

        try:
            # 查找现有记录
            model = db.session.get(TaskModel, task.id)

            if model is None:
                # 新增
                logger.debug(f"[TaskRepo] 新增任务记录: {task.id}")
                model = self._to_model(task)
                db.session.add(model)
            else:
                # 更新 - 乐观锁检查
                if model.version != task.version:
                    logger.error(f"❌ [TaskRepo] 并发冲突: task_id={task.id}, db_version={model.version}, entity_version={task.version}")
                    raise ValueError(f"任务已被其他请求修改: {task.id}")

                logger.debug(f"[TaskRepo] 更新任务记录: {task.id}")
                self._update_model(model, task)

                # 版本号递增
                task._version += 1
                model.version = task._version

            db.session.commit()
            logger.info(f"✅ [TaskRepo] 任务保存成功: task_id={task.id}, version={task.version}")

            # 发布领域事件
            for event in task.domain_events:
                event_bus.publish(event)

            # 清空已发布的事件
            task.clear_domain_events()

        except ValueError:
            # 并发冲突，直接抛出
            db.session.rollback()
            raise
        except Exception as e:
            logger.error(f"❌ [TaskRepo] 任务保存失败: task_id={task.id}, error={e}", exc_info=True)
            db.session.rollback()
            raise

    def find_by_id(self, task_id: str) -> Optional[Task]:
        """根据 ID 查找任务"""
        model = db.session.get(TaskModel, task_id)
        if model is None or model.is_deleted:
            return None
        return self._to_entity(model)

    def find_by_status(self, status: str, limit: int = 100) -> List[Task]:
        """根据状态查找任务"""
        models = db.session.query(TaskModel).filter(
            TaskModel.status == status,
            TaskModel.is_deleted == False
        ).order_by(TaskModel.created_at.asc(), TaskModel.id.asc()).limit(limit).all()

        return [self._to_entity(m) for m in models]

    def find_pending_tasks(self, limit: int = 100) -> List[Task]:
        """查找待执行任务"""
        return self.find_by_status('pending', limit)

    def find_by_intent_id(self, intent_id: str) -> List[Task]:
        """根据意图 ID 查找任务"""
        models = db.session.query(TaskModel).filter(
            TaskModel.source_intent_id == intent_id,
            TaskModel.is_deleted == False
        ).all()

        return [self._to_entity(m) for m in models]

    def delete(self, task_id: str) -> None:
        """删除任务（软删除）"""
        model = db.session.get(TaskModel, task_id)
        if model:
            model.is_deleted = True
            db.session.commit()

    def count_by_status(self, status: str) -> int:
        """统计指定状态的任务数量"""
        return db.session.query(TaskModel).filter(
            TaskModel.status == status,
            TaskModel.is_deleted == False
        ).count()

    def find_active_tasks_by_gpu(self, gpu_id: int) -> List[Task]:
        """查找指定 GPU 上的活跃任务"""
        models = db.session.query(TaskModel).filter(
            TaskModel.gpu_id == gpu_id,
            TaskModel.status.in_(['pending', 'queued', 'running']),
            TaskModel.is_deleted == False
        ).all()

        return [self._to_entity(m) for m in models]

    # ==================== Data Mapper ====================

    def _to_entity(self, model: TaskModel) -> Task:
        """ORM 模型 -> 领域实体"""
        # 解析参数
        params_dict = {}
        if model.params:
            try:
                params_dict = json.loads(model.params) if isinstance(model.params, str) else model.params
            except json.JSONDecodeError as e:
                logger.error(f"❌ [TaskRepo] 参数 JSON 解析失败: task_id={model.id}, error={e}")
                params_dict = {}
            except Exception as e:
                logger.error(f"❌ [TaskRepo] 参数解析异常: task_id={model.id}, error={e}")
                params_dict = {}

        workflow_data = {}
        if model.workflow_data:
            try:
                workflow_data = json.loads(model.workflow_data) if isinstance(model.workflow_data, str) else model.workflow_data
            except json.JSONDecodeError as e:
                logger.error(f"❌ [TaskRepo] workflow_data JSON 解析失败: task_id={model.id}, error={e}")
                workflow_data = {}
            except Exception as e:
                logger.error(f"❌ [TaskRepo] workflow_data 解析异常: task_id={model.id}, error={e}")
                workflow_data = {}

        params = TaskParams(
            prompt=model.prompt,
            negative_prompt=model.negative_prompt,
            workflow_data=workflow_data,
            extra_params=params_dict,
        )

        # 解析输出
        output = None
        if model.image_url or model.output_data:
            output_data = {}
            if model.output_data:
                try:
                    output_data = json.loads(model.output_data) if isinstance(model.output_data, str) else model.output_data
                except json.JSONDecodeError as e:
                    logger.error(f"❌ [TaskRepo] output_data JSON 解析失败: task_id={model.id}, error={e}")
                    output_data = {}
                except Exception as e:
                    logger.error(f"❌ [TaskRepo] output_data 解析异常: task_id={model.id}, error={e}")
                    output_data = {}

            output = TaskOutput(
                image_url=model.image_url,
                thumbnail_url=model.thumbnail_url,
                output_data=output_data,
            )

        # 解析错误
        error = None
        if model.error_message:
            error = TaskError(
                message=model.error_message,
                traceback=model.error_traceback,
            )

        # 解析资产使用
        loras_used = None
        if model.loras_used:
            try:
                loras_used = json.loads(model.loras_used) if isinstance(model.loras_used, str) else model.loras_used
            except json.JSONDecodeError as e:
                logger.error(f"❌ [TaskRepo] loras_used JSON 解析失败: task_id={model.id}, error={e}")
                loras_used = None
            except Exception as e:
                logger.error(f"❌ [TaskRepo] loras_used 解析异常: task_id={model.id}, error={e}")
                loras_used = None

        asset_usage = AssetUsage(
            checkpoint_name=model.checkpoint_name,
            loras_used=loras_used,
            preset_id=model.preset_id,
        )

        # 创建实体
        task = Task(
            task_id=model.id,
            task_type=model.task_type,
            engine_type=EngineType(model.engine_type),
            original_prompt=model.original_prompt,
            params=params,
            status=TaskStatus(model.status),
            gpu_id=model.gpu_id,
            source_intent_id=model.source_intent_id,
            asset_usage=asset_usage,
            uploaded_image_path=model.uploaded_image_path,
            created_at=model.created_at,
        )

        # 恢复状态
        task._version = model.version
        task._output = output
        task._error = error
        task._healing_attempts = model.healing_attempts
        task._token_used = model.token_used
        task._started_at = model.started_at
        task._completed_at = model.completed_at
        task._updated_at = model.updated_at
        task._is_favorite = model.is_favorite
        task._user_rating = model.user_rating
        task._notes = model.notes
        task._tags = model.tags

        return task

    def _to_model(self, task: Task) -> TaskModel:
        """领域实体 -> ORM 模型（新增）"""
        model = TaskModel(
            id=task.id,
            version=task.version,
            task_type=task.task_type,
            engine_type=task.engine_type.value,
            original_prompt=task.original_prompt,
            status=task.status.value,
            gpu_id=task.gpu_id,
            healing_attempts=task.healing_attempts,
            token_used=task.token_used,
            source_intent_id=task.source_intent_id,
            uploaded_image_path=task._uploaded_image_path,
            created_at=task.created_at,
            updated_at=task._updated_at,
            started_at=task.started_at,
            completed_at=task.completed_at,
        )

        # 参数
        if task.params:
            model.prompt = task.params.prompt
            model.negative_prompt = task.params.negative_prompt
            model.workflow_data = json.dumps(task.params.workflow_data) if task.params.workflow_data else None
            model.params = json.dumps(task.params.extra_params) if task.params.extra_params else None

        # 输出
        if task.output:
            model.image_url = task.output.image_url
            model.thumbnail_url = task.output.thumbnail_url
            model.output_data = json.dumps(task.output.output_data) if task.output.output_data else None

        # 错误
        if task.error:
            model.error_message = task.error.message
            model.error_traceback = task.error.traceback

        # 资产使用
        if task.asset_usage:
            model.checkpoint_name = task.asset_usage.checkpoint_name
            model.loras_used = json.dumps(task.asset_usage.loras_used) if task.asset_usage.loras_used else None
            model.preset_id = task.asset_usage.preset_id

        # 用户交互
        model.is_favorite = task._is_favorite
        model.user_rating = task._user_rating
        model.notes = task._notes
        model.tags = task._tags

        # 执行时间
        model.execution_time_ms = task.execution_time_ms

        return model

    def _update_model(self, model: TaskModel, task: Task) -> None:
        """更新 ORM 模型"""
        model.version = task.version
        model.status = task.status.value
        model.gpu_id = task.gpu_id
        model.healing_attempts = task.healing_attempts
        model.token_used = task.token_used
        model.updated_at = task._updated_at
        model.started_at = task.started_at
        model.completed_at = task.completed_at

        # 参数
        if task.params:
            model.prompt = task.params.prompt
            model.negative_prompt = task.params.negative_prompt
            model.workflow_data = json.dumps(task.params.workflow_data) if task.params.workflow_data else None
            model.params = json.dumps(task.params.extra_params) if task.params.extra_params else None

        # 输出
        if task.output:
            model.image_url = task.output.image_url
            model.thumbnail_url = task.output.thumbnail_url
            model.output_data = json.dumps(task.output.output_data) if task.output.output_data else None

        # 错误
        if task.error:
            model.error_message = task.error.message
            model.error_traceback = task.error.traceback

        # 资产使用
        if task.asset_usage:
            model.checkpoint_name = task.asset_usage.checkpoint_name
            model.loras_used = json.dumps(task.asset_usage.loras_used) if task.asset_usage.loras_used else None
            model.preset_id = task.asset_usage.preset_id

        # 用户交互
        model.is_favorite = task._is_favorite
        model.user_rating = task._user_rating
        model.notes = task._notes
        model.tags = task._tags

        # 执行时间
        model.execution_time_ms = task.execution_time_ms
