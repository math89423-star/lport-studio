"""任务 ORM 模型（基础设施层）"""
from src.core.extensions import db
from datetime import datetime
import uuid


class TaskModel(db.Model):
    """任务 ORM 模型

    这是基础设施层的数据模型，用于 SQLAlchemy ORM 映射。
    与领域层的 Task 实体分离，遵循 Data Mapper 模式。
    """
    __tablename__ = 'task_logs'
    __table_args__ = {'extend_existing': True}

    # 主键和版本控制
    id = db.Column(db.String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    version = db.Column(db.Integer, nullable=False, default=1)

    __mapper_args__ = {
        "version_id_col": version  # 乐观锁
    }

    # 基本信息
    task_type = db.Column(db.String(50), nullable=True)
    engine_type = db.Column(db.String(50), default='comfyui')
    original_prompt = db.Column(db.Text, nullable=False)

    # 参数
    prompt = db.Column(db.Text, nullable=True)
    negative_prompt = db.Column(db.Text, nullable=True)
    params = db.Column(db.Text, nullable=True)  # JSON
    workflow_data = db.Column(db.Text, nullable=True)  # JSON
    llm_prompt = db.Column(db.Text, nullable=True)

    # 状态
    status = db.Column(db.String(20), default='pending')

    # 输出
    image_url = db.Column(db.String(255), nullable=True)
    thumbnail_url = db.Column(db.String(255), nullable=True)
    output_data = db.Column(db.Text, nullable=True)  # JSON

    # 错误信息
    error_message = db.Column(db.Text, nullable=True)
    error_traceback = db.Column(db.Text, nullable=True)

    # 执行控制
    gpu_id = db.Column(db.Integer, nullable=True)
    healing_attempts = db.Column(db.Integer, default=0)
    token_used = db.Column(db.Integer, default=0)

    # 关联
    source_intent_id = db.Column(db.String(36), db.ForeignKey('structured_intent_records.intent_id'), nullable=True, index=True)
    uploaded_image_path = db.Column(db.String(500), nullable=True)

    # 资产使用
    checkpoint_name = db.Column(db.String(255), nullable=True)
    loras_used = db.Column(db.Text, nullable=True)  # JSON 数组
    preset_id = db.Column(db.String(36), nullable=True, index=True)

    # 用户交互
    is_deleted = db.Column(db.Boolean, default=False)
    is_archived = db.Column(db.Boolean, default=False)
    is_favorite = db.Column(db.Boolean, default=False)
    user_rating = db.Column(db.Integer, default=0)
    tags = db.Column(db.String(255), nullable=True)
    notes = db.Column(db.Text, nullable=True)

    # 其他
    execution_snapshot = db.Column(db.Text, nullable=True)
    base_model = db.Column(db.String(100), nullable=True)
    ai_tags = db.Column(db.Text, nullable=True)  # JSON

    # 时间戳
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    started_at = db.Column(db.DateTime, nullable=True)
    completed_at = db.Column(db.DateTime, nullable=True)
    execution_time_ms = db.Column(db.Integer, nullable=True)
