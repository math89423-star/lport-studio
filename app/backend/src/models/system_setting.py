"""系统设置 — 键值对存储，用于前端开关类配置。"""
from src.core.extensions import db


class SystemSetting(db.Model):
    __tablename__ = "system_settings"

    id = db.Column(db.Integer, primary_key=True)
    key = db.Column(db.String(128), unique=True, nullable=False, index=True)
    value = db.Column(db.Text, nullable=False)

    def __repr__(self):
        return f"<SystemSetting {self.key}={self.value[:40]}>"
