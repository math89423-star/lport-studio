"""创建任务用例"""
from typing import Optional

from src.domain.task import Task, EngineType, TaskParams, AssetUsage
from src.domain.task.repositories import TaskRepository
from src.application.dto import CreateTaskDTO, TaskResponseDTO
from src.utils.logger import global_logger as logger
from src.infrastructure.observability import trace_span


class CreateTaskUseCase:
    """创建任务用例

    应用层服务，负责编排创建任务的业务流程。
    遵循单一职责原则：只负责任务创建的用例编排。
    """

    def __init__(self, task_repository: TaskRepository):
        """初始化用例

        Args:
            task_repository: 任务仓储（依赖注入）
        """
        self._task_repository = task_repository

    @trace_span(
        name="application.task.create_task",
        attributes={
            "use_case": "create_task",
            "layer": "application"
        }
    )
    def execute(self, dto: CreateTaskDTO) -> TaskResponseDTO:
        """执行创建任务用例

        Args:
            dto: 创建任务 DTO

        Returns:
            TaskResponseDTO: 任务响应 DTO

        Raises:
            ValueError: 参数验证失败
        """
        logger.info(f"📝 [CreateTask] 开始创建任务: type={dto.task_type}, engine={dto.engine_type}, prompt={dto.original_prompt[:50] if dto.original_prompt else 'N/A'}...")

        # 1. 验证输入
        self._validate_input(dto)
        logger.debug(f"[CreateTask] 参数验证通过")

        # 2. 构建值对象
        params = TaskParams(
            prompt=dto.prompt,
            negative_prompt=dto.negative_prompt,
            workflow_data=dto.workflow_data,
            extra_params=dto.extra_params,
        )

        asset_usage = AssetUsage(
            checkpoint_name=dto.checkpoint_name,
            loras_used=dto.loras_used,
            preset_id=dto.preset_id,
        )

        # 3. 创建领域实体
        task = Task.create(
            task_type=dto.task_type,
            engine_type=EngineType(dto.engine_type),
            original_prompt=dto.original_prompt,
            params=params,
            gpu_id=dto.gpu_id,
            source_intent_id=dto.source_intent_id,
            asset_usage=asset_usage,
            uploaded_image_path=dto.uploaded_image_path,
        )
        logger.debug(f"[CreateTask] 领域实体创建成功: task_id={task.id}")

        # 4. 持久化
        self._task_repository.save(task)
        logger.info(f"✅ [CreateTask] 任务创建成功: task_id={task.id}, status={task.status.value}")

        # 5. 转换为 DTO 返回
        return self._to_response_dto(task)

    def _validate_input(self, dto: CreateTaskDTO) -> None:
        """验证输入参数

        Args:
            dto: 创建任务 DTO

        Raises:
            ValueError: 参数验证失败
        """
        if not dto.task_type:
            raise ValueError("task_type 不能为空")

        if not dto.engine_type:
            raise ValueError("engine_type 不能为空")

        if dto.engine_type not in ['comfyui', 'cloud', 'audioldm', 'custom']:
            raise ValueError(f"不支持的引擎类型: {dto.engine_type}")

        if not dto.original_prompt:
            raise ValueError("original_prompt 不能为空")

    def _to_response_dto(self, task: Task) -> TaskResponseDTO:
        """将领域实体转换为响应 DTO

        Args:
            task: 任务实体

        Returns:
            TaskResponseDTO: 任务响应 DTO
        """
        return TaskResponseDTO(
            id=task.id,
            task_type=task.task_type,
            engine_type=task.engine_type.value,
            status=task.status.value,
            original_prompt=task.original_prompt,
            prompt=task.params.prompt,
            negative_prompt=task.params.negative_prompt,
            image_url=task.output.image_url if task.output else None,
            thumbnail_url=task.output.thumbnail_url if task.output else None,
            output_data=task.output.output_data if task.output else None,
            error_message=task.error.message if task.error else None,
            gpu_id=task.gpu_id,
            healing_attempts=task.healing_attempts,
            token_used=task.token_used,
            execution_time_ms=task.execution_time_ms,
            created_at=task.created_at,
            started_at=task.started_at,
            completed_at=task.completed_at,
            is_favorite=task._is_favorite,
            user_rating=task._user_rating,
            notes=task._notes,
        )
