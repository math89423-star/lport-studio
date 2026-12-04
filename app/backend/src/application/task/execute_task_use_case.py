"""执行任务用例"""
from typing import Optional

from src.domain.task import Task, TaskOutput, TaskError
from src.domain.task.repositories import TaskRepository
from src.application.dto import UpdateTaskStatusDTO, TaskResponseDTO
from src.utils.logger import global_logger as logger
from src.infrastructure.observability import trace_span


class ExecuteTaskUseCase:
    """执行任务用例

    应用层服务，负责编排任务执行的业务流程。
    包括：开始任务、完成任务、失败任务、取消任务等。
    """

    def __init__(self, task_repository: TaskRepository):
        """初始化用例

        Args:
            task_repository: 任务仓储（依赖注入）
        """
        self._task_repository = task_repository

    @trace_span(
        name="application.task.start_task",
        attributes={"use_case": "start_task", "layer": "application"}
    )
    def start_task(self, task_id: str, gpu_id: Optional[int] = None) -> TaskResponseDTO:
        """开始执行任务

        Args:
            task_id: 任务 ID
            gpu_id: GPU ID

        Returns:
            TaskResponseDTO: 任务响应 DTO

        Raises:
            ValueError: 任务不存在或状态转换不合法
        """
        logger.info(f"🚀 [ExecuteTask] 开始执行任务: task_id={task_id}, gpu_id={gpu_id}")

        # 1. 加载任务
        task = self._load_task(task_id)

        # 2. 执行领域逻辑
        task.start(gpu_id=gpu_id)
        logger.debug(f"[ExecuteTask] 任务状态已更新为 running")

        # 3. 持久化
        self._task_repository.save(task)
        logger.info(f"✅ [ExecuteTask] 任务启动成功: task_id={task_id}")

        # 4. 返回 DTO
        return self._to_response_dto(task)

    @trace_span(
        name="application.task.complete_task",
        attributes={"use_case": "complete_task", "layer": "application"}
    )
    def complete_task(self, dto: UpdateTaskStatusDTO) -> TaskResponseDTO:
        """完成任务

        Args:
            dto: 更新任务状态 DTO

        Returns:
            TaskResponseDTO: 任务响应 DTO

        Raises:
            ValueError: 任务不存在或状态转换不合法
        """
        logger.info(f"✅ [ExecuteTask] 完成任务: task_id={dto.task_id}")

        # 1. 加载任务
        task = self._load_task(dto.task_id)

        # 2. 构建输出值对象
        output = TaskOutput(
            image_url=dto.image_url,
            thumbnail_url=dto.thumbnail_url,
            output_data=dto.output_data,
        )

        # 3. 执行领域逻辑
        task.complete(output)
        logger.debug(f"[ExecuteTask] 任务状态已更新为 completed")

        # 4. 持久化
        self._task_repository.save(task)
        logger.info(f"✅ [ExecuteTask] 任务完成成功: task_id={dto.task_id}, execution_time={task.execution_time_ms}ms")

        # 5. 返回 DTO
        return self._to_response_dto(task)

    @trace_span(
        name="application.task.fail_task",
        attributes={"use_case": "fail_task", "layer": "application"}
    )
    def fail_task(self, dto: UpdateTaskStatusDTO) -> TaskResponseDTO:
        """任务失败

        Args:
            dto: 更新任务状态 DTO

        Returns:
            TaskResponseDTO: 任务响应 DTO

        Raises:
            ValueError: 任务不存在或状态转换不合法
        """
        logger.warning(f"❌ [ExecuteTask] 任务失败: task_id={dto.task_id}, error={dto.error_message}")

        # 1. 加载任务
        task = self._load_task(dto.task_id)

        # 2. 构建错误值对象
        error = TaskError(
            message=dto.error_message or "Unknown error",
            traceback=dto.error_traceback,
        )

        # 3. 执行领域逻辑
        task.fail(error)

        # 4. 持久化
        self._task_repository.save(task)
        logger.info(f"[ExecuteTask] 任务失败状态已保存: task_id={dto.task_id}")

        # 5. 返回 DTO
        return self._to_response_dto(task)

    def cancel_task(self, task_id: str) -> TaskResponseDTO:
        """取消任务

        Args:
            task_id: 任务 ID

        Returns:
            TaskResponseDTO: 任务响应 DTO

        Raises:
            ValueError: 任务不存在或状态转换不合法
        """
        # 1. 加载任务
        task = self._load_task(task_id)

        # 2. 执行领域逻辑
        task.cancel()

        # 3. 持久化
        self._task_repository.save(task)

        # 4. 返回 DTO
        return self._to_response_dto(task)

    def retry_task(self, task_id: str) -> TaskResponseDTO:
        """重试任务

        Args:
            task_id: 任务 ID

        Returns:
            TaskResponseDTO: 任务响应 DTO

        Raises:
            ValueError: 任务不存在或不能重试
        """
        # 1. 加载任务
        task = self._load_task(task_id)

        # 2. 执行领域逻辑
        task.retry()

        # 3. 持久化
        self._task_repository.save(task)

        # 4. 返回 DTO
        return self._to_response_dto(task)

    def record_healing_attempt(self, task_id: str) -> TaskResponseDTO:
        """记录自愈尝试

        Args:
            task_id: 任务 ID

        Returns:
            TaskResponseDTO: 任务响应 DTO
        """
        # 1. 加载任务
        task = self._load_task(task_id)

        # 2. 执行领域逻辑
        task.record_healing_attempt()

        # 3. 持久化
        self._task_repository.save(task)

        # 4. 返回 DTO
        return self._to_response_dto(task)

    def record_token_usage(self, task_id: str, tokens: int) -> TaskResponseDTO:
        """记录 Token 使用量

        Args:
            task_id: 任务 ID
            tokens: Token 数量

        Returns:
            TaskResponseDTO: 任务响应 DTO
        """
        # 1. 加载任务
        task = self._load_task(task_id)

        # 2. 执行领域逻辑
        task.record_token_usage(tokens)

        # 3. 持久化
        self._task_repository.save(task)

        # 4. 返回 DTO
        return self._to_response_dto(task)

    def _load_task(self, task_id: str) -> Task:
        """加载任务

        Args:
            task_id: 任务 ID

        Returns:
            Task: 任务实体

        Raises:
            ValueError: 任务不存在
        """
        task = self._task_repository.find_by_id(task_id)
        if task is None:
            raise ValueError(f"任务不存在: {task_id}")
        return task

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
