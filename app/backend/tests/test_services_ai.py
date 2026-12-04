# backend/tests/test_services_ai.py
# AI Service 集成测试: CopilotSessionService / LLMConfigService / AssetMetadataService

import pytest

from src.services.ai.copilot.session_service import CopilotSessionService
from src.services.ai.llm_config_service import LLMConfigService
from src.services.ai.asset_metadata_service import AssetMetadataService


@pytest.mark.usefixtures('app_context')
class TestCopilotSessionService:
    """Copilot 会话 CRUD"""

    def test_get_sessions_paginated(self):
        items, total, pages = CopilotSessionService.get_sessions_paginated(1, 10)
        assert isinstance(items, list)
        assert total >= 0
        assert pages >= 0

    def test_get_session_not_found(self):
        session = CopilotSessionService.get_session('nonexistent-session-id')
        assert session is None

    def test_session_crud_cycle(self):
        """Create → verify → delete"""
        sid = '_pytest_test_session'
        # Clean up from previous failed run
        existing = CopilotSessionService.get_session(sid)
        if existing:
            CopilotSessionService.delete_session(existing)
            CopilotSessionService.save()

        # Create
        session = CopilotSessionService.create_session(sid, 'Test Session')
        CopilotSessionService.save()
        assert session.id == sid
        assert session.title == 'Test Session'

        # Update title
        CopilotSessionService.update_title(session, 'Updated Title')
        CopilotSessionService.save()
        assert session.title == 'Updated Title'

        # Delete
        CopilotSessionService.delete_session(session)
        CopilotSessionService.save()

        gone = CopilotSessionService.get_session(sid)
        assert gone is None


@pytest.mark.usefixtures('app_context')
class TestLLMConfigService:
    """LLM 配置 CRUD"""

    def test_list_all(self):
        configs = LLMConfigService.list_all()
        assert isinstance(configs, list)

    def test_get_by_id_not_found(self):
        config = LLMConfigService.get_by_id(99999)
        assert config is None


@pytest.mark.usefixtures('app_context')
class TestAssetMetadataService:
    """资产元数据查询"""

    def test_get_by_filename_not_found(self):
        record = AssetMetadataService.get_by_filename('nonexistent_model.safetensors')
        assert record is None
