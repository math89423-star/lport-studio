# app/models/workflow_preset.py

import uuid
import json
from datetime import datetime, UTC
from src.core.extensions import db


class WorkflowPreset(db.Model):
    """
    参数预设 - 支持两种模式：
    1. 新模式：绑定到 ParamSchema（推荐）
    2. 旧模式：绑定到 WorkflowTemplate（向后兼容）
    """
    __tablename__ = 'workflow_presets'

    id = db.Column(db.String(36), primary_key=True, default=lambda: str(uuid.uuid4()))

    # ---- 双模式外键 ----
    # 新模式：绑定到参数面单
    param_schema_id = db.Column(
        db.String(36),
        db.ForeignKey('param_schemas.id', ondelete='CASCADE'),
        nullable=True,
        index=True
    )

    # 旧模式：绑定到工作流模板（向后兼容）
    template_id = db.Column(
        db.String(36),
        db.ForeignKey('workflow_templates.id', ondelete='CASCADE'),
        nullable=True,
        index=True
    )

    name = db.Column(db.String(100), nullable=False)
    description = db.Column(db.Text, nullable=True)

    # 核心载荷：与 exposed_params 的 key 一一对应的值字典
    # 格式：{"seed_3": 42, "cfg_scale_10": 7.5, "checkpoint_4": "sd_xl_base.safetensors", ...}
    params_data = db.Column(db.Text, nullable=False)

    # 缩略图 URL（用于预设选择器和节点展示）
    thumbnail_url = db.Column(db.String(500), nullable=True)

    # 标签（最多 6 个，不重复）
    # 格式：JSON 数组 ["写实", "高质量", "慢速"]
    tags = db.Column(db.Text, nullable=True)

    is_default = db.Column(db.Boolean, default=False, index=True)
    usage_count = db.Column(db.Integer, default=0)

    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    # 关系
    param_schema = db.relationship('ParamSchema', backref='presets', lazy='select')
    template = db.relationship('WorkflowTemplate', backref='legacy_presets', lazy='select')

    def get_effective_schema(self):
        """
        获取有效的参数面单

        优先级：
        1. param_schema_id 存在 → 返回 ParamSchema
        2. template_id 存在 → 返回 template 的默认 ParamSchema
        3. 否则 → None
        """
        if self.param_schema_id and self.param_schema:
            return self.param_schema

        if self.template_id and self.template:
            return self.template.get_default_schema()

        return None

    def get_tags_list(self) -> list:
        """获取标签列表"""
        if not self.tags:
            return []
        if isinstance(self.tags, str):
            return json.loads(self.tags)
        return self.tags

    def set_tags(self, tags: list) -> None:
        """设置标签（最多 6 个，自动去重）"""
        if not tags:
            self.tags = None
            return

        # 去重并限制数量
        unique_tags = list(dict.fromkeys(tags))[:6]
        self.tags = json.dumps(unique_tags, ensure_ascii=False)

    def to_dict(self) -> dict:
        return {
            'id': self.id,
            'param_schema_id': self.param_schema_id,
            'template_id': self.template_id,
            'name': self.name,
            'description': self.description,
            'params_data': json.loads(self.params_data) if isinstance(self.params_data, str) else self.params_data,
            'is_default': self.is_default,
            'usage_count': self.usage_count,
            'thumbnail_url': self.thumbnail_url,
            'tags': self.get_tags_list(),
            'created_at': self.created_at.isoformat(),
            'updated_at': self.updated_at.isoformat(),
        }

    def to_export_dict(self) -> dict:
        """导出格式 — 包含参数面单或模板名称，方便脱离数据库识别"""
        d = self.to_dict()

        # 优先使用参数面单信息
        if self.param_schema:
            d['param_schema_name'] = self.param_schema.name
            d['param_schema_version'] = self.param_schema.version
        elif self.template:
            d['template_name'] = self.template.name

        d['lport_preset_version'] = '1.0'
        d['exported_at'] = datetime.now(UTC).isoformat()
        return d

    def __repr__(self):
        return f'<WorkflowPreset {self.name} (schema={self.param_schema_id}, template={self.template_id})>'
