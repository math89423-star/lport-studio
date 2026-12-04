# backend/app/models/chat_model.py
from src.core.extensions import db
from datetime import datetime
import uuid

class CopilotSession(db.Model):
    __tablename__ = 'copilot_sessions'
    id = db.Column(db.String(100), primary_key=True, default=lambda: str(uuid.uuid4()))
    title = db.Column(db.String(100), default="New Copilot Session")
    engine_type = db.Column(db.String(20), nullable=True)
    workflow_mode = db.Column(db.String(20), nullable=True)
    source_meta = db.Column(db.JSON, nullable=True)  # {"source":"pipeline","pipeline_id":"..."}
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    messages = db.relationship('CopilotMessage', backref='session', cascade="all, delete-orphan", lazy=True)
    def to_dict(self) -> dict:
        return {
            'id': self.id,
            'title': self.title,
            'engine_type': self.engine_type,
            'workflow_mode': self.workflow_mode,
            'metadata': self.source_meta,
            'created_at': self.created_at.isoformat(),
            'updated_at': self.updated_at.isoformat()
        }

class CopilotMessage(db.Model):
    __tablename__ = 'copilot_messages'
    id = db.Column(db.Integer, primary_key=True)
    session_id = db.Column(db.String(100), db.ForeignKey('copilot_sessions.id'), nullable=False)
    role = db.Column(db.String(20), nullable=False)
    content = db.Column(db.Text, nullable=False)
    image_url = db.Column(db.String(500), nullable=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, nullable=True)  # 编辑时间戳, null=未编辑
    def to_dict(self) -> dict:
        return {'id': self.id, 'role': self.role, 'content': self.content, 'image_url': self.image_url, 'created_at': self.created_at.isoformat(), 'updated_at': self.updated_at.isoformat() if self.updated_at else None}


class SessionAttachment(db.Model):
    """会话级资料档案 — 用户上传的文档/参考图, 经处理后注入 LLM 上下文。

    生命周期绑定 CopilotSession: 会话删除 → 级联删除记录 + 磁盘文件。
    processed 字段存处理后的结构化产物 (非原始字节):
      - doc:  [{index: int, heading: str, text: str}]  切块条目
      - image: {vlm_description: str}                 VLM 描述
    """
    __tablename__ = 'session_attachments'
    id = db.Column(db.Integer, primary_key=True)
    session_id = db.Column(db.String(100), db.ForeignKey('copilot_sessions.id'), nullable=False)
    filename = db.Column(db.String(300), nullable=False)
    kind = db.Column(db.String(10), nullable=False)        # 'doc' | 'image'
    storage_path = db.Column(db.String(500), nullable=False)
    processed = db.Column(db.JSON, nullable=True)           # 处理后的结构化产物
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    session = db.relationship('CopilotSession', backref=db.backref('attachments', cascade="all, delete-orphan", lazy=True))

    def to_dict(self) -> dict:
        d = {
            'id': self.id,
            'session_id': self.session_id,
            'filename': self.filename,
            'kind': self.kind,
            'storage_path': self.storage_path,
            'processed': self.processed,
            'created_at': self.created_at.isoformat(),
        }
        # 图片类附件生成可访问 URL (供前端缩略图)
        if self.kind == 'image':
            import os as _os
            fname = _os.path.basename(self.storage_path)
            d['url'] = f"/api/generate/image/copilot_uploads/{fname}"
        return d

