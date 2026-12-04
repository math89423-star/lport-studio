# backend/app/services/system_setting_service.py
# SystemSetting 键值读写服务 — api/settings 侧一律经由本服务

from typing import Optional

from src.core.extensions import db
from src.models.system_setting import SystemSetting


class SystemSettingService:
    """system_setting 表的读写闸（api 层不直接摸 ORM）。"""

    @staticmethod
    def get_value(key: str) -> Optional[str]:
        """读取单键值，不存在返回 None（默认值语义由调用方持有）。"""
        row = SystemSetting.query.filter_by(key=key).first()
        return row.value if row else None

    @staticmethod
    def set_value(key: str, value: str) -> None:
        """写入或更新单键值。"""
        row = SystemSetting.query.filter_by(key=key).first()
        if row:
            row.value = value
        else:
            db.session.add(SystemSetting(key=key, value=value))
        db.session.commit()
