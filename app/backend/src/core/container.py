"""依赖注入容器

负责创建和管理应用层、领域层、基础设施层的依赖关系。
"""
# Task
from src.infrastructure.persistence.repositories.task_repository_impl import TaskRepositoryImpl
from src.application.task import CreateTaskUseCase, GetTaskUseCase, ExecuteTaskUseCase

# Workflow
from src.infrastructure.persistence.repositories.workflow_repository_impl import (
    SQLAlchemyWorkflowTemplateRepository,
)
from src.application.workflow.create_workflow_use_case import CreateWorkflowTemplateUseCase
from src.application.workflow.get_workflow_use_case import GetWorkflowTemplateUseCase
from src.application.workflow.list_workflows_use_case import ListWorkflowTemplatesUseCase
from src.application.workflow.generate_workflow_use_case import GenerateWorkflowUseCase

# Cluster
from src.infrastructure.persistence.repositories.gpu_repository_impl import (
    SQLAlchemyGPUNodeRepository,
)


class DependencyContainer:
    """依赖注入容器

    使用简单的工厂模式管理依赖。
    在生产环境中，可以考虑使用更强大的 DI 框架（如 dependency-injector）。
    """

    _instance = None

    def __new__(cls):
        if cls._instance is None:
            cls._instance = super().__new__(cls)
            cls._instance._initialized = False
        return cls._instance

    def __init__(self):
        if self._initialized:
            return

        # Task - 基础设施层
        self._task_repository = None

        # Task - 应用层
        self._create_task_use_case = None
        self._get_task_use_case = None
        self._execute_task_use_case = None

        # Workflow - 基础设施层
        self._workflow_repository = None

        # Workflow - 应用层
        self._create_workflow_use_case = None
        self._get_workflow_use_case = None
        self._list_workflows_use_case = None
        self._generate_workflow_use_case = None

        # Cluster - 基础设施层
        self._gpu_node_repository = None

        self._initialized = True

    # ==================== 仓储 ====================

    @property
    def task_repository(self):
        """获取任务仓储实例（单例）"""
        if self._task_repository is None:
            self._task_repository = TaskRepositoryImpl()
        return self._task_repository

    # ==================== 应用服务 ====================

    @property
    def create_task_use_case(self) -> CreateTaskUseCase:
        """获取创建任务用例实例（单例）"""
        if self._create_task_use_case is None:
            self._create_task_use_case = CreateTaskUseCase(self.task_repository)
        return self._create_task_use_case

    @property
    def get_task_use_case(self) -> GetTaskUseCase:
        """获取查询任务用例实例（单例）"""
        if self._get_task_use_case is None:
            self._get_task_use_case = GetTaskUseCase(self.task_repository)
        return self._get_task_use_case

    @property
    def execute_task_use_case(self) -> ExecuteTaskUseCase:
        """获取执行任务用例实例（单例）"""
        if self._execute_task_use_case is None:
            self._execute_task_use_case = ExecuteTaskUseCase(self.task_repository)
        return self._execute_task_use_case

    # ==================== Workflow 仓储 ====================

    @property
    def workflow_repository(self):
        """获取工作流模板仓储实例（单例）"""
        if self._workflow_repository is None:
            self._workflow_repository = SQLAlchemyWorkflowTemplateRepository()
        return self._workflow_repository

    # ==================== Workflow 应用服务 ====================

    @property
    def create_workflow_use_case(self) -> CreateWorkflowTemplateUseCase:
        """获取创建工作流模板用例实例（单例）"""
        if self._create_workflow_use_case is None:
            self._create_workflow_use_case = CreateWorkflowTemplateUseCase(
                self.workflow_repository
            )
        return self._create_workflow_use_case

    @property
    def get_workflow_use_case(self) -> GetWorkflowTemplateUseCase:
        """获取查询工作流模板用例实例（单例）"""
        if self._get_workflow_use_case is None:
            self._get_workflow_use_case = GetWorkflowTemplateUseCase(
                self.workflow_repository
            )
        return self._get_workflow_use_case

    @property
    def list_workflows_use_case(self) -> ListWorkflowTemplatesUseCase:
        """获取列出工作流模板用例实例（单例）"""
        if self._list_workflows_use_case is None:
            self._list_workflows_use_case = ListWorkflowTemplatesUseCase(
                self.workflow_repository
            )
        return self._list_workflows_use_case

    @property
    def generate_workflow_use_case(self) -> GenerateWorkflowUseCase:
        """获取生成工作流用例实例（单例）"""
        if self._generate_workflow_use_case is None:
            self._generate_workflow_use_case = GenerateWorkflowUseCase(
                self.workflow_repository
            )
        return self._generate_workflow_use_case

    # ==================== Cluster 仓储 ====================

    @property
    def gpu_node_repository(self):
        """获取 GPU 节点仓储实例（单例）"""
        if self._gpu_node_repository is None:
            self._gpu_node_repository = SQLAlchemyGPUNodeRepository()
        return self._gpu_node_repository

    def reset(self):
        """重置容器（主要用于测试）"""
        # Task
        self._task_repository = None
        self._create_task_use_case = None
        self._get_task_use_case = None
        self._execute_task_use_case = None

        # Workflow
        self._workflow_repository = None
        self._create_workflow_use_case = None
        self._get_workflow_use_case = None
        self._list_workflows_use_case = None
        self._generate_workflow_use_case = None

        # Cluster
        self._gpu_node_repository = None


# 全局容器实例
container = DependencyContainer()
