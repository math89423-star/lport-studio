# src/domain/workflow/entities/workflow_template.py
"""工作流模板领域实体"""

from typing import Optional, List, Dict, Any
from datetime import datetime
from dataclasses import dataclass, field

from src.domain.workflow.value_objects.workflow_mode import EngineScope, MediaType, TaskType
from src.domain.workflow.value_objects.exposed_param import ExposedParam


@dataclass
class WorkflowTemplate:
    """
    工作流模板聚合根

    职责：
    1. 封装工作流模板的业务规则
    2. 维护模板的一致性
    3. 提供业务操作方法

    铁律遵守：
    - 铁律一（物理解耦）：不依赖 ComfyUI 节点结构
    - 铁律二（动态反射）：从数据库动态加载
    - 铁律三（语义隔离）：只定义暴露参数，不定义如何修改工作流
    """
    id: str
    name: str
    description: Optional[str]
    icon: str

    # 三级分组
    engine_scope: EngineScope
    media_type: MediaType
    task_type: TaskType

    # 版本控制
    schema_version: str

    # 黑箱货物（绝不解析内部连线）
    target_engine: str
    api_workflow: Dict[str, Any]
    frontend_workflow: Optional[Dict[str, Any]]
    topological_order: Optional[List[str]]

    # 物流调度元数据
    requires_image: bool
    min_vram_mb: int
    estimated_time_sec: int
    is_published: bool
    is_draft: bool
    sort_order: int
    is_builtin: bool
    model_family: Optional[str]
    thumbnail: Optional[str]

    # 运营数据
    total_uses: int = 0
    success_count: int = 0
    avg_rating: float = 0.0

    # 时间戳
    created_at: datetime = field(default_factory=datetime.utcnow)
    updated_at: datetime = field(default_factory=datetime.utcnow)

    # 参数面单（关联的 ParamSchema）
    param_schemas: List['ParamSchema'] = field(default_factory=list)

    def __post_init__(self):
        """初始化后验证"""
        self._validate()

    def _validate(self):
        """业务规则验证"""
        if not self.name or len(self.name) > 100:
            raise ValueError("模板名称不能为空且不能超过 100 字符")

        if not self.api_workflow:
            raise ValueError("api_workflow 不能为空")

        if self.min_vram_mb < 0:
            raise ValueError("min_vram_mb 不能为负数")

        if self.estimated_time_sec < 0:
            raise ValueError("estimated_time_sec 不能为负数")

    @property
    def success_rate(self) -> float:
        """成功率"""
        if self.total_uses == 0:
            return 0.0
        return round(self.success_count / self.total_uses * 100, 1)

    def get_default_schema(self) -> Optional['ParamSchema']:
        """获取默认参数面单"""
        if not self.param_schemas:
            return None

        # 查找标记为默认的
        default = next((s for s in self.param_schemas if s.is_default), None)
        return default or self.param_schemas[0]

    def get_effective_params(self) -> List[ExposedParam]:
        """
        获取有效的参数定义（解耦架构核心方法）

        优先级：
        1. 默认 ParamSchema (is_default=True)
        2. 第一个 ParamSchema
        3. 空列表
        """
        schema = self.get_default_schema()
        if schema:
            return schema.get_fields_list()
        return []

    def get_visible_params(self) -> List[ExposedParam]:
        """获取可见参数（hidden != true）"""
        return [p for p in self.get_effective_params() if p.is_visible()]

    def increment_usage(self, success: bool = True):
        """增加使用次数"""
        self.total_uses += 1
        if success:
            self.success_count += 1
        self.updated_at = datetime.utcnow()

    def update_rating(self, new_rating: float):
        """更新评分"""
        if not 0 <= new_rating <= 5:
            raise ValueError("评分必须在 0-5 之间")

        # 简单平均（实际应该用加权平均）
        if self.avg_rating == 0:
            self.avg_rating = new_rating
        else:
            self.avg_rating = (self.avg_rating + new_rating) / 2

        self.updated_at = datetime.utcnow()

    def publish(self):
        """发布模板"""
        if not self.api_workflow:
            raise ValueError("无法发布：api_workflow 为空")

        if not self.param_schemas:
            raise ValueError("无法发布：至少需要一个参数面单")

        self.is_published = True
        self.is_draft = False
        self.updated_at = datetime.utcnow()

    def unpublish(self):
        """取消发布"""
        self.is_published = False
        self.updated_at = datetime.utcnow()

    def to_catalog_dict(self) -> dict:
        """用户和 Agent 看到的精简商品目录——绝对不含工作流，避免 Token 爆炸"""
        return {
            'id': self.id,
            'name': self.name,
            'description': self.description,
            'icon': self.icon,
            'engine_scope': self.engine_scope.value,
            'media_type': self.media_type.value,
            'task_type': self.task_type.value,
            'target_engine': self.target_engine,
            'requires_image': self.requires_image,
            'is_builtin': self.is_builtin,
            'model_family': self.model_family,
            'thumbnail': f"/api/templates/{self.id}/thumbnail",
            'exposed_params': [p.to_dict() for p in self.get_visible_params()],
            'topological_order': self.topological_order,
            'estimated_time_sec': self.estimated_time_sec,
            'success_rate': self.success_rate,
            'total_uses': self.total_uses,
            'avg_rating': self.avg_rating
        }

    def to_admin_dict(self) -> dict:
        """管理员视图——包含完整的黑箱数据"""
        d = self.to_catalog_dict()
        d['api_workflow'] = self.api_workflow
        d['frontend_workflow'] = self.frontend_workflow
        d['param_schemas'] = [s.to_dict() for s in self.param_schemas]
        d['min_vram_mb'] = self.min_vram_mb
        d['is_published'] = self.is_published
        d['is_draft'] = self.is_draft
        d['exposed_params'] = [p.to_dict() for p in self.get_effective_params()]
        return d


@dataclass
class ParamSchema:
    """
    参数面单实体

    关系：一个工作流模板可以有多个参数面单（一个游戏，多种画面预设）
    """
    id: str
    workflow_template_id: Optional[str]
    is_default: bool
    name: str
    description: Optional[str]
    version: str
    engine_type: str
    fields: List[ExposedParam]
    is_builtin: bool
    is_published: bool
    category: Optional[str]
    usage_count: int = 0
    created_at: datetime = field(default_factory=datetime.utcnow)
    updated_at: datetime = field(default_factory=datetime.utcnow)

    def __post_init__(self):
        """初始化后验证"""
        self._validate()

    def _validate(self):
        """业务规则验证"""
        if not self.name or len(self.name) > 100:
            raise ValueError("参数面单名称不能为空且不能超过 100 字符")

        if not self.fields:
            raise ValueError("参数面单至少需要一个字段")

    def get_fields_list(self) -> List[ExposedParam]:
        """获取字段列表"""
        return self.fields

    def get_visible_fields(self) -> List[ExposedParam]:
        """获取可见字段（hidden != true）"""
        return [f for f in self.fields if f.is_visible()]

    def increment_usage(self):
        """增加使用次数"""
        self.usage_count += 1
        self.updated_at = datetime.utcnow()

    def to_dict(self) -> dict:
        """转换为字典"""
        return {
            'id': self.id,
            'workflow_template_id': self.workflow_template_id,
            'is_default': self.is_default,
            'name': self.name,
            'description': self.description,
            'version': self.version,
            'engine_type': self.engine_type,
            'fields': [f.to_dict() for f in self.fields],
            'is_builtin': self.is_builtin,
            'is_published': self.is_published,
            'category': self.category,
            'usage_count': self.usage_count,
            'field_count': len(self.fields),
            'hidden_count': sum(1 for f in self.fields if not f.is_visible()),
            'created_at': self.created_at.isoformat() if self.created_at else None,
            'updated_at': self.updated_at.isoformat() if self.updated_at else None
        }

    def to_summary_dict(self) -> dict:
        """摘要格式 - 用于模板卡片展示"""
        return {
            'id': self.id,
            'name': self.name,
            'isDefault': self.is_default,
            'fieldCount': len(self.fields),
            'hiddenCount': sum(1 for f in self.fields if not f.is_visible()),
        }
