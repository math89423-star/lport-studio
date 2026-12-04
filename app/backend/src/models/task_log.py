# backend/app/models/task_log.py
from src.core.extensions import db
from datetime import datetime
import uuid
import json

class TaskLog(db.Model):
    __tablename__ = 'task_logs'
    __table_args__ = {'extend_existing': True}

    id = db.Column(db.String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    version = db.Column(db.Integer, nullable=False, default=1)
    
    __mapper_args__ = {
        "version_id_col": version
    }
    
    # Agent 熔断账本
    healing_attempts = db.Column(db.Integer, default=0) # 记录自愈次数
    token_used = db.Column(db.Integer, default=0) # 记录当前任务烧掉的 LLM Toke
    task_type = db.Column(db.String(50), nullable=True) 
    engine_type = db.Column(db.String(50), default='comfyui')

    # 保留 workflow_data 和 image_url 以保证当前 ComfyUI 前端完全不崩
    prompt = db.Column(db.Text, nullable=True) 
    negative_prompt = db.Column(db.Text, nullable=True) 
    params = db.Column(db.Text, nullable=True) 
    workflow_data = db.Column(db.Text, nullable=True) 
    
    original_prompt = db.Column(db.Text, nullable=False)
    llm_prompt = db.Column(db.Text, nullable=True) 
    
    status = db.Column(db.String(20), default='pending') 
    image_url = db.Column(db.String(255), nullable=True)
    # 通用输出载荷 (可存放 {"images": [...], "audio": "...", "text": "..."})
    output_data = db.Column(db.Text, nullable=True)
    error_message = db.Column(db.Text, nullable=True)    
    error_traceback = db.Column(db.Text, nullable=True)

    gpu_id = db.Column(db.Integer, nullable=True) 

    is_deleted = db.Column(db.Boolean, default=False) 
    execution_snapshot = db.Column(db.Text, nullable=True) 
    user_rating = db.Column(db.Integer, default=0) 

    is_archived = db.Column(db.Boolean, default=False)
    is_favorite = db.Column(db.Boolean, default=False)
    tags = db.Column(db.String(255), nullable=True)
    thumbnail_url = db.Column(db.String(255), nullable=True)
    notes = db.Column(db.Text, nullable=True)
    display_name = db.Column(db.String(200), nullable=True)  # 用户可编辑的图片名称，默认任务 ID

    base_model = db.Column(db.String(100), nullable=True)
    ai_tags = db.Column(db.Text, nullable=True)

    # 🔧 新增：上传图片的临时路径（用于 img2img、inpaint、template）
    uploaded_image_path = db.Column(db.String(500), nullable=True)

    # 🔧 AI 副驾 v2.0：关联的意图 ID（用于画师回溯需求）
    source_intent_id = db.Column(db.String(36), db.ForeignKey('structured_intent_records.intent_id'), nullable=True, index=True)

    # 🔧 参数单管理：记录任务使用的模型资产
    checkpoint_name = db.Column(db.String(255), nullable=True)
    loras_used = db.Column(db.Text, nullable=True)  # JSON 数组: ["add_detail.safetensors", "xxx.safetensors"]
    preset_id = db.Column(db.String(36), nullable=True, index=True)  # 关联的参数单 ID

    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    started_at = db.Column(db.DateTime, nullable=True)
    completed_at = db.Column(db.DateTime, nullable=True)
    execution_time_ms = db.Column(db.Integer, nullable=True) 

    def to_dict(self) -> dict:
        parsed_params = {}
        if self.params:
            try: parsed_params = json.loads(self.params) if isinstance(self.params, str) else self.params
            except Exception: pass
                
        parsed_workflow = {}
        if self.workflow_data:
            try: parsed_workflow = json.loads(self.workflow_data) if isinstance(self.workflow_data, str) else self.workflow_data
            except Exception: pass

        parsed_tags = []
        if self.ai_tags:
            try: parsed_tags = json.loads(self.ai_tags) if isinstance(self.ai_tags, str) else self.ai_tags
            except Exception: pass
            
        parsed_output = {}
        if self.output_data:
            try: parsed_output = json.loads(self.output_data) if isinstance(self.output_data, str) else self.output_data
            except Exception: pass

        return {
            'id': self.id,
            'task_type': self.task_type,
            'engine_type': self.engine_type,
            'status': self.status,
            'healing_attempts': self.healing_attempts,
            'token_used': self.token_used,
            'image_url': self.image_url,
            'thumbnail_url': self.thumbnail_url,
            'output_data': parsed_output,
            'gpu_id': self.gpu_id if self.gpu_id != -1 else "AUTO",
            'error_message': self.error_message,
            'error_traceback': self.error_traceback,
            'execution_time_ms': self.execution_time_ms,
            'created_at': self.created_at.isoformat() + 'Z',
            'is_favorite': self.is_favorite,
            'user_rating': self.user_rating,
            'notes': self.notes
        }