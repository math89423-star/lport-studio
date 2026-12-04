# backend/app/models/copilot_models.py

from src.core.extensions import db
from datetime import datetime, UTC
import json


class StructuredIntentRecord(db.Model):
    """
    结构化意图记录表

    存储 AI 副驾 v2.0 的 StructuredIntent 对象
    是 Copilot 对话全程的一等公民数据对象
    """
    __tablename__ = 'structured_intent_records'

    VALID_TRANSITIONS = {
        'draft':       ['clarified'],
        'clarified':   ['synthesized', 'draft'],
        'synthesized': ['executed', 'draft'],
        'executed':    ['draft'],
    }

    def transition_to(self, new_status: str) -> None:
        allowed = self.VALID_TRANSITIONS.get(self.status, [])
        if new_status not in allowed:
            raise ValueError(
                f"非法状态转换: {self.status} -> {new_status} (允许: {allowed})"
            )
        self.status = new_status

    def reset_to_draft(self) -> None:
        if self.status != 'draft':
            self.status = 'draft'

    # 主键
    id = db.Column(db.Integer, primary_key=True, autoincrement=True)

    # 意图 UUID（全局唯一）
    intent_id = db.Column(db.String(36), unique=True, nullable=False, index=True)

    # 意图标题（用户可编辑）
    title = db.Column(db.String(200), nullable=True)

    # 完整的 StructuredIntent JSON 载荷
    # 包含: raw_inputs, dimensions (七维), asset_pack, lineage, provenance 等
    payload_json = db.Column(db.Text, nullable=False)

    # Schema 版本（用于兼容性处理）
    schema_version = db.Column(db.String(16), nullable=False, default='v1.0')

    # 父意图 ID（用于画师回溯需求）
    parent_intent_id = db.Column(db.String(36), nullable=True, index=True)

    # 关联的会话 ID（可选，用于多轮对话场景）
    session_id = db.Column(db.String(100), db.ForeignKey('copilot_sessions.id'), nullable=True)

    # 意图状态
    # draft: 草稿（Harvest/Expand 阶段）
    # clarified: 已澄清（Clarify 阶段完成）
    # synthesized: 已合成（Synthesize 阶段完成，生成了 GenerationPlan）
    # executed: 已执行（任务已提交）
    status = db.Column(db.String(20), nullable=False, default='draft', index=True)

    # 时间戳
    created_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow, onupdate=datetime.utcnow)

    # 关系：一个意图可能产生多个任务
    tasks = db.relationship('TaskLog', backref='source_intent', lazy='dynamic')

    def __repr__(self):
        return f'<StructuredIntentRecord {self.intent_id} - {self.title}>'

    def to_dict(self) -> dict:
        """转换为字典（用于 API 响应）"""
        return {
            'id': self.id,
            'intent_id': self.intent_id,
            'title': self.title,
            'payload': json.loads(self.payload_json) if self.payload_json else None,
            'schema_version': self.schema_version,
            'parent_intent_id': self.parent_intent_id,
            'session_id': self.session_id,
            'status': self.status,
            'created_at': self.created_at.isoformat() if self.created_at else None,
            'updated_at': self.updated_at.isoformat() if self.updated_at else None,
        }

    @staticmethod
    def from_intent(intent_dict: dict, session_id: int = None):
        """
        从 StructuredIntent 字典创建记录

        Args:
            intent_dict: 完整的 StructuredIntent 对象
            session_id: 可选的会话 ID

        Returns:
            StructuredIntentRecord 实例
        """
        return StructuredIntentRecord(
            intent_id=intent_dict.get('intent_id'),
            title=intent_dict.get('title'),
            payload_json=json.dumps(intent_dict, ensure_ascii=False),
            schema_version=intent_dict.get('schema_version', 'v1.0'),
            parent_intent_id=intent_dict.get('lineage', {}).get('parent_intent_id'),
            session_id=session_id,
            status='draft'
        )


class AssetMetadataRecord(db.Model):
    """
    资产元数据记录表

    存储用户为每个 checkpoint/LoRA/controlnet 手工维护的描述信息
    是 Copilot 做资产感知路由的基石
    """
    __tablename__ = 'asset_metadata_records'

    # 主键
    id = db.Column(db.Integer, primary_key=True, autoincrement=True)

    # 资产类型
    # checkpoint, lora, controlnet, vae, upscale_model, embedding
    asset_type = db.Column(db.String(50), nullable=False, index=True)

    # 资产文件名（不含路径，作为唯一标识）
    filename = db.Column(db.String(255), nullable=False, unique=True, index=True)

    # 资产完整路径（相对于 ComfyUI models 目录）
    file_path = db.Column(db.String(500), nullable=True)

    # 完整的 AssetMetadata JSON 载荷
    # 包含: architecture, semantic, triggers, usage_scenarios, stats 等
    metadata_json = db.Column(db.Text, nullable=False)

    # Schema 版本
    schema_version = db.Column(db.String(16), nullable=False, default='v1.0')

    # 快速查询字段（从 metadata_json 中提取，用于索引）
    architecture_family = db.Column(db.String(50), nullable=True, index=True)  # sdxl, pony, illustrious 等
    semantic_role = db.Column(db.String(50), nullable=True, index=True)  # base, character, style, detail 等

    # 用户评分（1-5 星）
    user_rating = db.Column(db.Integer, nullable=True)

    # 是否启用（用户可以禁用某些资产）
    is_enabled = db.Column(db.Boolean, nullable=False, default=True, index=True)

    # 时间戳
    created_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow, onupdate=datetime.utcnow)

    # 最后使用时间（用于统计）
    last_used_at = db.Column(db.DateTime, nullable=True)

    # 使用次数（用于统计）
    usage_count = db.Column(db.Integer, nullable=False, default=0)

    def __repr__(self):
        return f'<AssetMetadataRecord {self.asset_type} - {self.filename}>'

    def to_dict(self) -> dict:
        """转换为字典（用于 API 响应）。metadata_json 经 migrate_card 升级为 v1.1 结构。"""
        from src.domain.assets.asset_card import migrate_card

        raw_metadata = json.loads(self.metadata_json) if self.metadata_json else {}
        migrated = migrate_card(raw_metadata)

        return {
            'id': self.id,
            'asset_type': self.asset_type,
            'filename': self.filename,
            'file_path': self.file_path,
            'metadata': migrated,
            'schema_version': migrated.get('schema_version', 'v1.1'),
            'architecture_family': migrated.get('architecture_family') or self.architecture_family,
            'semantic_role': migrated.get('semantic_role') or self.semantic_role,
            'is_enabled': self.is_enabled,
            'created_at': self.created_at.isoformat() if self.created_at else None,
            'updated_at': self.updated_at.isoformat() if self.updated_at else None,
            'last_used_at': self.last_used_at.isoformat() if self.last_used_at else None,
            'usage_count': self.usage_count,
        }

    @staticmethod
    def from_metadata(asset_type: str, filename: str, metadata_dict: dict):
        """
        从 AssetMetadata 字典创建记录（兼容旧 v1.0 和 v1.1 结构）。
        """
        from src.domain.assets.asset_card import validate_asset_card, migrate_card

        # 先迁移旧格式再校验
        metadata_dict = migrate_card(metadata_dict)
        card = validate_asset_card(metadata_dict)

        # 提取快速查询字段
        architecture_family = card.architecture_family.value if card.architecture_family else None
        semantic_role = getattr(card, 'semantic_role', None)
        if semantic_role and hasattr(semantic_role, 'value'):
            semantic_role = semantic_role.value

        return AssetMetadataRecord(
            asset_type=asset_type,
            filename=filename,
            file_path=card.file_path,
            metadata_json=card.model_dump_json(),
            schema_version='v1.1',
            architecture_family=architecture_family,
            semantic_role=semantic_role,
            is_enabled=card.is_enabled,
        )

    def update_usage_stats(self) -> None:
        """更新使用统计"""
        self.usage_count += 1
        self.last_used_at = datetime.now(UTC)
