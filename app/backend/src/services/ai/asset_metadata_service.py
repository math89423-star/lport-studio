# backend/app/services/ai/asset_metadata_service.py
# 资产元数据服务 — 替代 api/system/asset_metadata.py 中的裸 Model.query

from typing import Optional, List
from src.core.extensions import db
from src.models.copilot_models import AssetMetadataRecord


class AssetMetadataService:
    """AssetMetadataRecord CRUD"""

    @staticmethod
    def query() -> 'flask_sqlalchemy.BaseQuery':
        """返回基础查询对象，供上层动态添加 filter"""
        return AssetMetadataRecord.query

    @staticmethod
    def get_by_filename(filename: str) -> Optional[AssetMetadataRecord]:
        return AssetMetadataRecord.query.filter_by(filename=filename).first()

    @staticmethod
    def create(record: AssetMetadataRecord) -> None:
        db.session.add(record)

    @staticmethod
    def delete(record: AssetMetadataRecord) -> None:
        db.session.delete(record)

    @staticmethod
    def save() -> None:
        db.session.commit()

    @staticmethod
    def rollback() -> None:
        db.session.rollback()
