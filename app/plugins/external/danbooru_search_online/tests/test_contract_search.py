"""
test_contract_search.py — REST search 插件 IO 契约测试

验证:
  1. 输入 schema 校验通过 (有效输入 / 缺失必填字段)
  2. 输出 schema 校验通过
  3. 输出 provenance 标记正确
  4. 外部候选 origin="external_plugin"
  5. 超时/unavailable fallback
"""

import pytest
import json
from unittest.mock import AsyncMock, patch, MagicMock
import httpx

import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent.parent))

from external.danbooru_search_online.adapter_rest import (
    DanbooruSearchRESTPlugin,
    SearchPluginInput,
    SearchPluginOutput,
)


class TestSearchInputSchema:
    """输入 Schema 校验"""

    def test_valid_minimal_input(self):
        """最小有效输入"""
        inp = SearchPluginInput(query="白色水手服的女孩")
        assert inp.query == "白色水手服的女孩"
        assert inp.search_mode == "scene"
        assert inp.category_filter == "general"

    def test_valid_full_input(self):
        """完整输入"""
        inp = SearchPluginInput(
            query="一个穿白色水手服的少女在大雨中奔跑",
            search_mode="scene",
            category_filter="all",
            top_k=5,
            limit=80,
            popularity_weight=0.15,
            show_nsfw=False,
        )
        assert inp.top_k == 5

    def test_missing_query_fails(self):
        """缺少 query 应失败"""
        with pytest.raises(Exception):
            SearchPluginInput()  # query is required


class TestSearchOutputSchema:
    """输出 Schema 校验"""

    def test_output_schema_valid(self):
        """有效输出"""
        out = SearchPluginOutput(
            status="ok",
            tags_string="white_serafuku, rain",
            candidates_json="{}",
            candidate_count=2,
        )
        assert out.status == "ok"
        assert out.candidate_count == 2

    def test_output_schema_error(self):
        """错误状态输出"""
        out = SearchPluginOutput(
            status="timeout",
            tags_string="",
            candidates_json="{}",
            candidate_count=0,
        )
        assert out.status == "timeout"


class TestPluginMetadata:
    """插件元数据"""

    def test_metadata(self):
        plugin = DanbooruSearchRESTPlugin()
        meta = plugin.metadata
        assert meta.name == "danbooru_search_rest"
        assert meta.category == "plugin"
        assert "external" in meta.tags

    def test_input_schema(self):
        plugin = DanbooruSearchRESTPlugin()
        schema = plugin.get_input_schema()
        assert schema is SearchPluginInput

    def test_output_schema(self):
        plugin = DanbooruSearchRESTPlugin()
        schema = plugin.get_output_schema()
        assert schema is SearchPluginOutput


class TestPluginExecute:
    """execute() 契约"""

    @pytest.fixture
    def plugin(self):
        return DanbooruSearchRESTPlugin()

    @pytest.mark.asyncio
    async def test_execute_success(self, plugin):
        """正常搜索返回"""
        mock_response = {
            "tags_all": "white_serafuku, rain, running",
            "results": [
                {"tag": "white_serafuku", "cn_name": "白色水手服", "category": "General",
                 "final_score": 0.95, "nsfw": "0", "source": "白色水手服", "wiki": "白色水手服上衣"},
                {"tag": "rain", "cn_name": "雨", "category": "General",
                 "final_score": 0.88, "nsfw": "0", "source": "大雨", "wiki": "降水天气"},
            ],
        }

        mock_resp = MagicMock()
        mock_resp.json.return_value = mock_response
        mock_resp.raise_for_status = MagicMock()

        with patch("httpx.AsyncClient.post", AsyncMock(return_value=mock_resp)):
            result = await plugin.execute(
                {"query": "白色水手服雨中奔跑"},
                {"session_id": "test-001"},
            )

        assert result["status"] == "ok"
        assert len(json.loads(result["candidates_json"])["candidates"]) == 2
        assert "white_serafuku" in result["tags_string"]
        # Provenance
        assert "third_party_data=True" in result["provenance_note"]
        assert "not_lport_owned=True" in result["provenance_note"]

    @pytest.mark.asyncio
    async def test_execute_timeout(self, plugin):
        """超时 fallback"""
        with patch("httpx.AsyncClient.post", AsyncMock(side_effect=httpx.TimeoutException("timeout"))):
            result = await plugin.execute(
                {"query": "test"},
                {"session_id": "test-002"},
            )

        assert result["status"] == "timeout"
        assert result["candidate_count"] == 0
        assert result["tags_string"] == ""

    @pytest.mark.asyncio
    async def test_execute_unavailable(self, plugin):
        """服务不可用 fallback"""
        with patch("httpx.AsyncClient.post", AsyncMock(side_effect=httpx.ConnectError("refused"))):
            result = await plugin.execute(
                {"query": "test"},
                {"session_id": "test-003"},
            )

        assert result["status"] == "unavailable"
        assert result["candidate_count"] == 0

    @pytest.mark.asyncio
    async def test_origin_is_external(self, plugin):
        """所有候选 origin 必须是 external_plugin"""
        mock_response = {
            "tags_all": "test_tag",
            "results": [
                {"tag": "test_tag", "cn_name": "测试标签", "category": "General",
                 "final_score": 0.9, "nsfw": "0", "source": "test", "wiki": ""},
            ],
        }
        mock_resp = MagicMock()
        mock_resp.json.return_value = mock_response
        mock_resp.raise_for_status = MagicMock()

        with patch("httpx.AsyncClient.post", AsyncMock(return_value=mock_resp)):
            result = await plugin.execute({"query": "test"}, {})

        candidates_data = json.loads(result["candidates_json"])
        for c in candidates_data["candidates"]:
            assert c["origin"] == "external_plugin", f"Expected origin=external_plugin, got {c['origin']}"

    @pytest.mark.asyncio
    async def test_nsfw_filtered_when_disabled(self, plugin):
        """show_nsfw=false 时过滤 NSFW 标签"""
        mock_response = {
            "tags_all": "safe_tag, nsfw_tag",
            "results": [
                {"tag": "safe_tag", "cn_name": "安全", "category": "General",
                 "final_score": 0.9, "nsfw": "0", "source": "test", "wiki": ""},
                {"tag": "nsfw_tag", "cn_name": "敏感", "category": "General",
                 "final_score": 0.8, "nsfw": "1", "source": "test", "wiki": ""},
            ],
        }
        mock_resp = MagicMock()
        mock_resp.json.return_value = mock_response
        mock_resp.raise_for_status = MagicMock()

        with patch("httpx.AsyncClient.post", AsyncMock(return_value=mock_resp)):
            result = await plugin.execute({"query": "test", "show_nsfw": False}, {})

        candidates = json.loads(result["candidates_json"])["candidates"]
        tags = [c["tag"] for c in candidates]
        assert "safe_tag" in tags
        assert "nsfw_tag" not in tags
