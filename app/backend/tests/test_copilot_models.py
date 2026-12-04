# backend/tests/test_copilot_v2_models.py

"""
Phase 1 单元测试 - Copilot v2.0 数据模型

测试范围:
1. StructuredIntentRecord 模型
2. AssetMetadataRecord 模型
3. AssetPackResolver 服务
"""

import pytest
import json
from datetime import datetime
from src import create_app
from src.core.extensions import db
from src.models.copilot_models import StructuredIntentRecord, AssetMetadataRecord
from src.services.ai.asset_pack_resolver import AssetPackResolver


@pytest.fixture
def app():
    """创建测试应用"""
    app = create_app()
    app.config['TESTING'] = True
    app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///:memory:'

    with app.app_context():
        db.create_all()
        yield app
        db.session.remove()
        db.drop_all()


@pytest.fixture
def client(app):
    """创建测试客户端"""
    return app.test_client()


class TestStructuredIntentRecord:
    """测试 StructuredIntentRecord 模型"""

    def test_create_intent_record(self, app):
        """测试创建意图记录"""
        with app.app_context():
            intent_dict = {
                'intent_id': 'test-intent-001',
                'title': '测试意图',
                'schema_version': 'v1.0',
                'raw_inputs': {
                    'text_fragments': ['画一个雷电将军']
                },
                'dimensions': {
                    'subject': {
                        'primary_character': '雷电将军'
                    }
                },
                'lineage': {
                    'parent_intent_id': None
                }
            }

            record = StructuredIntentRecord.from_intent(intent_dict)
            db.session.add(record)
            db.session.commit()

            # 验证
            assert record.id is not None
            assert record.intent_id == 'test-intent-001'
            assert record.title == '测试意图'
            assert record.schema_version == 'v1.0'
            assert record.status == 'draft'

            # 验证 payload_json
            payload = json.loads(record.payload_json)
            assert payload['intent_id'] == 'test-intent-001'
            assert payload['raw_inputs']['text_fragments'][0] == '画一个雷电将军'

    def test_intent_to_dict(self, app):
        """测试意图记录转字典"""
        with app.app_context():
            intent_dict = {
                'intent_id': 'test-intent-002',
                'title': '测试意图2',
                'schema_version': 'v1.0',
                'raw_inputs': {},
                'dimensions': {},
                'lineage': {}
            }

            record = StructuredIntentRecord.from_intent(intent_dict)
            db.session.add(record)
            db.session.commit()

            result = record.to_dict()

            assert result['intent_id'] == 'test-intent-002'
            assert result['title'] == '测试意图2'
            assert result['status'] == 'draft'
            assert 'created_at' in result
            assert 'updated_at' in result


class TestAssetMetadataRecord:
    """测试 AssetMetadataRecord 模型"""

    def test_create_asset_metadata(self, app):
        """测试创建资产元数据"""
        with app.app_context():
            metadata = {
                'schema_version': 'v1.1',
                'asset_type': 'lora',
                'filename': 'raiden_shogun_v2.safetensors',
                'display_name': '雷电将军 v2',
                'architecture_family': 'sdxl',
                'semantic_role': 'character',
                'primary_trigger': 'raiden_shogun',
                'alternative_triggers': ['raiden', 'shogun'],
                'trigger_mode': 'explicit',
                'user_notes': '测试 LoRA'
            }

            record = AssetMetadataRecord.from_metadata(
                asset_type='lora',
                filename='raiden_shogun_v2.safetensors',
                metadata_dict=metadata
            )
            db.session.add(record)
            db.session.commit()

            # 验证
            assert record.id is not None
            assert record.asset_type == 'lora'
            assert record.filename == 'raiden_shogun_v2.safetensors'
            assert record.architecture_family == 'sdxl'
            assert record.semantic_role == 'character'
            assert record.is_enabled is True
            assert record.usage_count == 0


class TestAssetPackResolver:
    """测试 AssetPackResolver 服务"""

    def test_get_by_filename_exists(self, app):
        """测试根据文件名查询（存在）"""
        with app.app_context():
            # 创建测试数据
            metadata = {
                'schema_version': 'v1.1',
                'asset_type': 'lora',
                'filename': 'test_character.safetensors',
                'architecture_family': 'sdxl',
                'semantic_role': 'character',
                'primary_trigger': 'test_char',
                'trigger_mode': 'explicit',
                'user_notes': ''
            }

            record = AssetMetadataRecord.from_metadata(
                asset_type='lora',
                filename='test_character.safetensors',
                metadata_dict=metadata
            )
            db.session.add(record)
            db.session.commit()

            # 查询
            result = AssetPackResolver.get_by_filename('test_character.safetensors')

            # 验证
            assert result is not None
            assert result['filename'] == 'test_character.safetensors'
            assert result['architecture_family'] == 'sdxl'
            assert result['semantic_role'] == 'character'


if __name__ == '__main__':
    pytest.main([__file__, '-v'])
