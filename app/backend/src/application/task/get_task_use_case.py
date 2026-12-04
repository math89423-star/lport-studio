"""查询任务用例"""
from typing import Optional, List

from src.domain.task import Task
from src.domain.task.repositories import TaskRepository
from src.application.dto import TaskResponseDTO, TaskQueryDTO


class GetTaskUseCase:
    """查询任务用例

    应用层服务，负责编排查询任务的业务流程。
    """

    def __init__(self, task_repository: TaskRepository):
        """初始化用例

        Args:
            task_repository: 任务仓储（依赖注入）
        """
        self._task_repository = task_repository

    def execute(self, task_id: str) -> Optional[TaskResponseDTO]:
        """根据 ID 查询任务

        Args:
            task_id: 任务 ID

        Returns:
            Optional[TaskResponseDTO]: 任务响应 DTO，不存在则返回 None
        """
        task = self._task_repository.find_by_id(task_id)
        if task is None:
            return None

        return self._to_response_dto(task)

    def execute_query(self, query_dto: TaskQueryDTO) -> List[TaskResponseDTO]:
        """根据查询条件查询任务列表

        Args:
            query_dto: 查询条件 DTO

        Returns:
            List[TaskResponseDTO]: 任务响应 DTO 列表
        """
        tasks = []

        # 根据不同条件查询
        if query_dto.task_id:
            task = self._task_repository.find_by_id(query_dto.task_id)
            if task:
                tasks = [task]
        elif query_dto.status:
            tasks = self._task_repository.find_by_status(
                query_dto.status,
                limit=query_dto.limit
            )
        elif query_dto.source_intent_id:
            tasks = self._task_repository.find_by_intent_id(query_dto.source_intent_id)
        elif query_dto.gpu_id is not None:
            tasks = self._task_repository.find_active_tasks_by_gpu(query_dto.gpu_id)
        else:
            # 默认查询 pending 任务
            tasks = self._task_repository.find_pending_tasks(limit=query_dto.limit)

        return [self._to_response_dto(task) for task in tasks]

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
