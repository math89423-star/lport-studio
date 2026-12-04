from src.core.extensions import db
from datetime import datetime, timezone


class CloudEngineConfig(db.Model):
    """云端引擎配置模型

    支持多种云端模型提供商：
    - gpt_image: OpenAI/VectorEngine gpt-image-2
    - gemini: Google Gemini
    - flux: Replicate Flux
    - 其他云端模型...
    """
    __tablename__ = 'cloud_engine_configs'

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(50), nullable=False)
    provider = db.Column(db.String(50), nullable=False, default='gpt_image')  # gpt_image, gemini, flux, etc.
    api_key = db.Column(db.String(200), nullable=False)
    base_url = db.Column(db.String(200), nullable=False, default='https://api.vectorengine.ai')
    model_name = db.Column(db.String(100), nullable=False, default='gpt-image-2')
    is_active = db.Column(db.Boolean, default=False)

    # 通用参数（不同 provider 可能使用不同的参数）
    default_background = db.Column(db.String(20), nullable=False, default='auto')
    default_moderation = db.Column(db.String(20), nullable=False, default='auto')

    created_at = db.Column(db.DateTime, default=lambda: datetime.now(timezone.utc))
    updated_at = db.Column(db.DateTime, default=lambda: datetime.now(timezone.utc), onupdate=lambda: datetime.now(timezone.utc))

    def to_dict(self) -> dict:
        return {
            'id': self.id,
            'name': self.name,
            'provider': self.provider,
            # 列表接口不返回明文 Key；前端只关心“是否已配置”
            'api_key': '***' if self.api_key else '',
            'api_key_set': bool(self.api_key),
            'api_base': self.base_url,
            'model': self.model_name,
            'enabled': self.is_active,
            'default_background': self.default_background,
            'default_moderation': self.default_moderation,
            'created_at': self.created_at.isoformat() if self.created_at else None,
            'updated_at': self.updated_at.isoformat() if self.updated_at else None
        }

