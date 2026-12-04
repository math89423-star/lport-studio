# backend/tests/test_reasoning_effort.py
# reasoning_effort 字段: 归一化 + settings CRUD 透传
# DB 隔离走 conftest.py 统一 tmp 库 (DB-3/DB-4)，不碰 instance/ 真实库。
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))  # app/backend → src.*
sys.path.insert(0, str(Path(__file__).parent.parent.parent.parent))  # repo 根 → app.plugins.*

import pytest

from src.services.ai.llm_config_service import (
    REASONING_EFFORT_LEVELS,
    normalize_reasoning_effort,
)
from app.plugins.functional.common.llm.llm_client import LLMClient


class TestNormalizeReasoningEffort:
    """归一化函数：五档通过，其余一律 None"""

    def test_five_levels_pass(self):
        assert REASONING_EFFORT_LEVELS == ("minimal", "low", "medium", "high", "xhigh")
        for level in REASONING_EFFORT_LEVELS:
            assert normalize_reasoning_effort(level) == level

    def test_case_and_space_tolerant(self):
        assert normalize_reasoning_effort(" High ") == "high"
        assert normalize_reasoning_effort("XHigh") == "xhigh"

    def test_invalid_to_none(self):
        assert normalize_reasoning_effort(None) is None
        assert normalize_reasoning_effort("") is None
        assert normalize_reasoning_effort("ultra") is None
        assert normalize_reasoning_effort(123) is None
        assert normalize_reasoning_effort("medium ") == "medium"


def _make_config(client, **overrides):
    payload = {
        "name": "effort-test",
        "provider": "opencode",
        "api_key": "test-key",
        "base_url": "https://opencode.ai/zen/go/v1",
        "model": "muse-spark-test",
    }
    payload.update(overrides)
    resp = client.post("/api/settings/llm/", json=payload)
    assert resp.status_code == 201, resp.get_json()
    return resp.get_json()["data"]


@pytest.mark.usefixtures("app_context")
class TestReasoningEffortAPI:
    """settings llm CRUD 透传（tmp 库）"""

    def test_create_with_effort(self, client):
        data = _make_config(client, reasoning_effort="high")
        assert data["reasoning_effort"] == "high"

    def test_create_invalid_effort_normalized_to_null(self, client):
        data = _make_config(client, name="effort-invalid", reasoning_effort="ultra")
        assert data["reasoning_effort"] is None

    def test_create_without_effort_defaults_null(self, client):
        data = _make_config(client, name="effort-default")
        assert data["reasoning_effort"] is None

    def test_update_effort_roundtrip(self, client):
        data = _make_config(client, name="effort-update")
        cfg_id = data["id"]
        resp = client.put(f"/api/settings/llm/{cfg_id}", json={"reasoning_effort": "low"})
        assert resp.status_code == 200
        assert resp.get_json()["data"]["reasoning_effort"] == "low"
        # 非法值更新归一为 null
        resp = client.put(f"/api/settings/llm/{cfg_id}", json={"reasoning_effort": "turbo"})
        assert resp.status_code == 200
        assert resp.get_json()["data"]["reasoning_effort"] is None

    def test_list_exposes_field(self, client):
        _make_config(client, name="effort-list", reasoning_effort="xhigh")
        resp = client.get("/api/settings/llm/")
        assert resp.status_code == 200
        rows = resp.get_json()["data"]
        assert any(
            r.get("name") == "effort-list" and r.get("reasoning_effort") == "xhigh"
            for r in rows
        )

    def test_get_llm_config_from_db_passthrough(self, client):
        data = _make_config(client, name="effort-passthrough", reasoning_effort="medium")
        cfg = LLMClient().get_llm_config_from_db(str(data["id"]))
        assert cfg["reasoning_effort"] == "medium"
