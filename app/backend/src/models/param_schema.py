# app/models/param_schema.py
# 参数面单 - 绑定到工作流模板的参数预设

import uuid
import json
from datetime import datetime, UTC
from src.core.extensions import db

class ParamSchema(db.Model):
    """
    参数面单 - 绑定到工作流模板

    关系：一个工作流模板可以有多个参数面单（一个游戏，多种画面预设）
    每个参数面单只属于一个工作流模板。

    铁律遵守：
    - 铁律一（物理解耦）：独立表，不依赖 ComfyUI 节点
    - 铁律二（动态反射）：从数据库动态加载，无硬编码
    - 铁律三（语义隔离）：只定义"暴露什么参数"，不定义"如何修改工作流"
    """
    __tablename__ = 'param_schemas'
    __table_args__ = {'extend_existing': True}

    id = db.Column(db.String(36), primary_key=True, default=lambda: str(uuid.uuid4()))

    # ---- 归属工作流模板 ----
    workflow_template_id = db.Column(
        db.String(36),
        db.ForeignKey('workflow_templates.id', ondelete='CASCADE'),
        nullable=True,
        index=True
    )
    is_default = db.Column(db.Boolean, default=False)

    # ---- 基础信息 ----
    name = db.Column(db.String(100), nullable=False)
    description = db.Column(db.Text, nullable=True)
    version = db.Column(db.String(20), nullable=False, default='1.0.0')

    # ---- 引擎类型 ----
    engine_type = db.Column(db.String(50), nullable=False, default='comfyui', index=True)
    # cloud 引擎下的具体 provider：gpt_image / flux / gemini / ...
    # comfyui 等本地引擎下此字段为 None
    provider = db.Column(db.String(50), nullable=True, index=True)

    # ---- 参数定义（核心载荷）----
    # 每个 field 包含 "hidden": true/false 标记
    # [
    #   {
    #     "key": "seed",
    #     "label": "随机种子",
    #     "type": "int",
    #     "default": -1,
    #     "hidden": false,
    #     "inject": [{"node_id": "3", "field": "seed"}],
    #     "semantic_role": "seed"
    #   }
    # ]
    fields = db.Column(db.Text, nullable=False)

    # ---- 元数据 ----
    is_builtin = db.Column(db.Boolean, default=False, index=True)
    is_published = db.Column(db.Boolean, default=False, index=True)
    category = db.Column(db.String(50), nullable=True, index=True)

    # ---- 缩略图（用于节点块左上角展示）----
    thumbnail_url = db.Column(db.String(500), nullable=True)

    # ---- 统计数据 ----
    usage_count = db.Column(db.Integer, default=0)

    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    # ---- 关系 ----
    template = db.relationship('WorkflowTemplate', backref=db.backref('param_schemas', lazy='select', cascade='all, delete-orphan'), overlaps="param_schemas,template")

    def to_dict(self):
        fields = self.get_fields_list()
        return {
            'id': self.id,
            'workflow_template_id': self.workflow_template_id,
            'is_default': self.is_default,
            'name': self.name,
            'description': self.description,
            'version': self.version,
            'engine_type': self.engine_type,
            'provider': self.provider,
            'fields': fields,
            'is_builtin': self.is_builtin,
            'is_published': self.is_published,
            'category': self.category,
            'thumbnail_url': self.thumbnail_url,
            'usage_count': self.usage_count,
            'field_count': len(fields),
            'hidden_count': sum(1 for f in fields if f.get('hidden')),
            'created_at': self.created_at.isoformat() if self.created_at else None,
            'updated_at': self.updated_at.isoformat() if self.updated_at else None
        }

    def to_summary_dict(self):
        """摘要格式 - 用于模板卡片展示"""
        fields = self.get_fields_list()
        return {
            'id': self.id,
            'name': self.name,
            'isDefault': self.is_default,
            'fieldCount': len(fields),
            'hiddenCount': sum(1 for f in fields if f.get('hidden')),
            'thumbnailUrl': self.thumbnail_url,
        }

    def to_export_dict(self):
        return {
            'lport_param_schema_version': '1.0',
            'name': self.name,
            'description': self.description,
            'version': self.version,
            'engine_type': self.engine_type,
            'provider': self.provider,
            'fields': self.get_fields_list(),
            'category': self.category,
            'exported_at': datetime.now(UTC).isoformat()
        }

    def get_fields_list(self):
        fields = []
        if isinstance(self.fields, str):
            fields = json.loads(self.fields)
        else:
            fields = self.fields or []

        # 前端期望 'name' 字段，但参数面单使用 'key'
        # 为了兼容，将 'key' 映射为 'name'
        result = []
        for f in fields:
            field_copy = f.copy()
            if 'key' in field_copy and 'name' not in field_copy:
                field_copy['name'] = field_copy['key']
            result.append(field_copy)
        return result

    def get_visible_fields(self):
        """获取可见参数（hidden != true）"""
        return [f for f in self.get_fields_list() if not f.get('hidden')]

    def __repr__(self):
        return f'<ParamSchema {self.name} v{self.version} ({self.engine_type}/{self.provider or "-"})>'


# ---- 自动同步到 plugin registry ----
# 任何路径对 ParamSchema 的 insert/update/delete 都会触发同步，
# 避免各处 CRUD 自己挂 _sync_registry 时漏写。
from sqlalchemy import event


def _sync_to_registry(schema: 'ParamSchema') -> None:
    try:
        from src.infrastructure.dynamic_plugin_loader import (
            register_param_schema,
            unregister_param_schema,
        )
        if schema.is_published:
            register_param_schema(schema)
        else:
            unregister_param_schema(schema.id)
    except Exception as e:
        import logging
        logging.getLogger(__name__).exception(
            f"ParamSchema {schema.id} registry 同步失败"
        )
        # 累计失败计数，供 health 端点暴露
        try:
            from src.infrastructure.observability.registry_health import record_sync_failure
            record_sync_failure(schema.id, str(e))
        except Exception:
            pass


def _drop_from_registry(schema_id: str) -> None:
    try:
        from src.infrastructure.dynamic_plugin_loader import unregister_param_schema
        unregister_param_schema(schema_id)
    except Exception as e:
        import logging
        logging.getLogger(__name__).exception(
            f"ParamSchema {schema_id} registry 移除失败"
        )
        try:
            from src.infrastructure.observability.registry_health import record_sync_failure
            record_sync_failure(schema_id, str(e))
        except Exception:
            pass


@event.listens_for(ParamSchema, 'after_insert')
def _on_param_schema_insert(mapper, connection, target: ParamSchema):
    _sync_to_registry(target)


@event.listens_for(ParamSchema, 'after_update')
def _on_param_schema_update(mapper, connection, target: ParamSchema):
    _sync_to_registry(target)


@event.listens_for(ParamSchema, 'after_delete')
def _on_param_schema_delete(mapper, connection, target: ParamSchema):
    _drop_from_registry(target.id)
