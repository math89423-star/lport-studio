# app/models/workflow_template.py
# 商品目录与黑箱包裹的数据模型

import os
import uuid
import json
from datetime import datetime
from src.core.extensions import db

class WorkflowTemplate(db.Model):
    __tablename__ = 'workflow_templates'
    __table_args__ = {'extend_existing': True}

    id = db.Column(db.String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    # ---- 产品目录信息 ----
    name = db.Column(db.String(100), nullable=False)
    description = db.Column(db.Text, nullable=True)
    category = db.Column(db.String(50), nullable=False, default='general')  # deprecated
    icon = db.Column(db.String(20), nullable=True, default='⚙️')

    # ---- 三级分组 ----
    engine_scope = db.Column(db.String(20), nullable=False, default='local')
    media_type = db.Column(db.String(20), nullable=False, default='image')
    task_type = db.Column(db.String(30), nullable=False, default='txt2img')

    # ---- 版本控制 ----
    schema_version = db.Column(db.String(16), nullable=False, default='v2.0')

    # ---- 黑箱货物 (铁律：绝不试图解析内部连线) ----
    target_engine = db.Column(db.String(50), nullable=False, default='comfyui')
    api_workflow = db.Column(db.Text, nullable=False)
    frontend_workflow = db.Column(db.Text, nullable=True)
    topological_order = db.Column(db.Text, nullable=True)

    # ---- 旧字段（deprecated，仅向后兼容读取）----
    exposed_params = db.Column(db.Text, nullable=True)

    # ---- 物流调度元数据 ----
    requires_image = db.Column(db.Boolean, default=False)
    min_vram_mb = db.Column(db.Integer, default=4000)
    estimated_time_sec = db.Column(db.Integer, default=30)
    is_published = db.Column(db.Boolean, default=False)
    is_draft = db.Column(db.Boolean, default=True)
    sort_order = db.Column(db.Integer, default=0)

    is_builtin = db.Column(db.Boolean, default=False)
    model_family = db.Column(db.String(50), nullable=True, default=None)
    thumbnail = db.Column(db.String(255), nullable=True)

    # ---- 运营数据（自动积累）----
    total_uses = db.Column(db.Integer, default=0)
    success_count = db.Column(db.Integer, default=0)
    avg_rating = db.Column(db.Float, default=0.0)

    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    # ---- 关系 ----
    # param_schemas: 通过 ParamSchema.template backref 自动注入 (one-to-many)

    @property
    def success_rate(self):
        # 历史模板可能没有运营统计（NULL），不能直接参与除法/比较
        return round((self.success_count or 0) / max(1, self.total_uses or 0) * 100, 1)

    def get_default_schema(self):
        """获取默认参数面单"""
        if not self.param_schemas:
            return None
        default = next((s for s in self.param_schemas if s.is_default), None)
        return default or self.param_schemas[0]

    def get_effective_params(self):
        """
        获取有效的参数定义（解耦架构核心方法）

        优先级：
        1. 默认 ParamSchema (is_default=True)
        2. 第一个 ParamSchema
        3. 旧 exposed_params（向后兼容）
        """
        schema = self.get_default_schema()
        if schema:
            return schema.get_fields_list()
        if self.exposed_params:
            return json.loads(self.exposed_params) if isinstance(self.exposed_params, str) else self.exposed_params
        return []

    def get_visible_params(self):
        """获取可见参数（hidden != true）"""
        return [p for p in self.get_effective_params() if not p.get('hidden')]

    def _parse_json(self, field):
        if not field:
            return None
        return json.loads(field) if isinstance(field, str) else field

    def to_catalog_dict(self) -> dict:
        """用户和 Agent 看到的精简商品目录——绝对不含工作流，避免 Token 爆炸"""
        return {
            'id': self.id, 'name': self.name, 'description': self.description,
            'category': self.category, 'icon': self.icon,
            'engine_scope': self.engine_scope, 'media_type': self.media_type, 'task_type': self.task_type,
            'target_engine': self.target_engine,
            'requires_image': self.requires_image,
            'is_builtin': self.is_builtin,
            'model_family': self.model_family,
            'thumbnail': f"/api/templates/{self.id}/thumbnail",
            'exposed_params': self.get_visible_params(),
            'topological_order': self._parse_json(self.topological_order),
            'estimated_time_sec': self.estimated_time_sec,
            'success_rate': self.success_rate,
            'total_uses': self.total_uses, 'avg_rating': self.avg_rating
        }

    def to_dict(self) -> dict:
        return {
            'id': self.id,
            'name': self.name,
            'description': self.description,
            'category': self.category,
            'icon': self.icon,
            'engine_scope': self.engine_scope,
            'media_type': self.media_type,
            'task_type': self.task_type,
            'target_engine': self.target_engine,
            'api_workflow': self._parse_json(self.api_workflow),
            'frontend_workflow': self._parse_json(self.frontend_workflow),
            'topological_order': self._parse_json(self.topological_order),
            'exposed_params': self.get_effective_params(),
            'param_schemas': [s.to_dict() for s in self.param_schemas],
            'requires_image': self.requires_image,
            'min_vram_mb': self.min_vram_mb,
            'estimated_time_sec': self.estimated_time_sec,
            'is_published': self.is_published,
            'is_draft': self.is_draft,
            'sort_order': self.sort_order,
            'model_family': self.model_family,
            'created_at': self.created_at.isoformat(),
            'updated_at': self.updated_at.isoformat()
        }

    def to_admin_dict(self) -> dict:
        """管理员视图——包含完整的黑箱数据"""
        d = self.to_catalog_dict()
        d['api_workflow'] = self._parse_json(self.api_workflow)
        d['frontend_workflow'] = self._parse_json(self.frontend_workflow)
        d['topological_order'] = self._parse_json(self.topological_order)
        d['param_schemas'] = [s.to_dict() for s in self.param_schemas]
        d['min_vram_mb'] = self.min_vram_mb
        d['is_published'] = self.is_published
        d['is_draft'] = self.is_draft
        d['model_family'] = self.model_family
        # exposed_params 返回完整列表（含 hidden），供 Scanner 还原
        d['exposed_params'] = self.get_effective_params()
        return d

    def to_marketplace_dict(self) -> dict:
        """前端市场格式：用于模板商店"""
        schema = self.get_default_schema()
        param_schemas_summary = [s.to_summary_dict() for s in self.param_schemas]

        return {
            "id": self.id,
            "name": self.name,
            "description": self.description or "",
            "thumbnail": f"/api/templates/{self.id}/thumbnail",
            "hasThumbnail": bool(self.thumbnail and os.path.exists(self.thumbnail)),
            "category": self.category or "general",
            "engineScope": self.engine_scope or "local",
            "mediaType": self.media_type or "image",
            "taskType": self.task_type or "txt2img",
            "tags": [],
            "difficulty": "beginner",
            "hasApiWorkflow": bool(self.api_workflow) and self.api_workflow != '{}',
            "hasFrontendWorkflow": bool(self.frontend_workflow),
            "paramSchemas": param_schemas_summary,
            "exposedParams": schema.get_visible_fields() if schema else [],
            "isBuiltin": self.is_builtin,
            "gpuCompatibility": {
                "minVRAM": round(self.min_vram_mb / 1024, 1) if self.min_vram_mb else 8,
                "recommended": ["RTX 4060", "RTX 3070"],
                "tested": ["RTX 4090", "RTX 4080"]
            },
            "stats": {
                "usageCount": self.total_uses or 0,
                "rating": self.avg_rating or 4.5,
                "ratingCount": 100,
                "favorites": self.total_uses or 0
            },
            "author": "AI Studio",
            "modelFamily": self.model_family or '',
            "createdAt": self.created_at.isoformat() if self.created_at else None,
            "updatedAt": self.updated_at.isoformat() if self.updated_at else None,
            "version": "1.0.0",
            "quickTryEnabled": True
        }

    @property
    def usage_count(self):
        return self.total_uses
