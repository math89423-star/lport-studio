# backend/tests/test_opencode_responses_route.py
# opencode /responses 路由: 模型族命中 → 原生分支调用包；其余 → None 走 LangChain。
# DB 隔离走 conftest.py 统一 tmp 库 (DB-3/DB-4)，零网络调用。
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))  # app/backend → src.*

import pytest

from src.services.ai.llm_service import (
    _build_opencode_responses_payload,
    _convert_tools_to_responses_function,
    _extract_opencode_responses_text,
    _resolve_opencode_responses,
    _split_responses_output,
)


class TestResponsesPayload:
    def test_minimal_shape(self):
        p = _build_opencode_responses_payload("muse-spark-x", "hi")
        assert p == {"model": "muse-spark-x", "input": "hi"}

    def test_effort_attached_when_set(self):
        p = _build_opencode_responses_payload("muse-spark-x", "hi", "high")
        assert p["reasoning"] == {"effort": "high"}

    def test_no_reasoning_when_unset(self):
        assert "reasoning" not in _build_opencode_responses_payload("m", "hi", None)


class TestResponsesExtractor:
    def test_joins_text_parts(self):
        data = {"output": [
            {"type": "message", "content": [{"type": "output_text", "text": "a"}, {"type": "output_text", "text": "b"}]},
            {"type": "reasoning", "content": [{"text": "thought"}]},
            "junk",
        ]}
        assert _extract_opencode_responses_text(data) == "a\nb"

    def test_empty_shapes(self):
        assert _extract_opencode_responses_text({}) == ""
        assert _extract_opencode_responses_text({"output": None}) == ""


class TestSplitResponsesOutput:
    def test_splits_texts_and_calls(self):
        out = [
            {"type": "message", "content": [{"type": "output_text", "text": "hi"}]},
            {"type": "function_call", "call_id": "c1", "name": "search_tags",
             "arguments": '{"q": "1girl"}'},
            {"type": "reasoning", "summary": []},
        ]
        texts, calls = _split_responses_output(out)
        assert texts == ["hi"]
        assert calls == [{"name": "search_tags", "call_id": "c1",
                           "arguments": '{"q": "1girl"}', "id": "c1"}]

    def test_call_without_name_ignored(self):
        _, calls = _split_responses_output([{"type": "function_call", "call_id": "c9"}])
        assert calls == []


class TestConvertToolsToResponses:
    def test_structured_tool_shape(self):
        import pydantic
        from langchain_core.tools import StructuredTool

        class _In(pydantic.BaseModel):
            q: str
            limit: int = 5

        def _fn(q: str, limit: int = 5):
            return q

        t = StructuredTool.from_function(
            func=_fn, name="search_tags", description="搜标签", args_schema=_In
        )
        converted = _convert_tools_to_responses_function([t])
        assert len(converted) == 1
        fn = converted[0]
        assert fn["type"] == "function"
        assert fn["name"] == "search_tags"
        assert fn["description"] == "搜标签"
        assert fn["parameters"]["type"] == "object"
        assert set(fn["parameters"]["properties"]) == {"q", "limit"}
        assert "q" in fn["parameters"].get("required", ["q"])

    def test_empty_and_broken_tools(self):
        assert _convert_tools_to_responses_function([]) == []
        assert _convert_tools_to_responses_function([object()]) == []


def _make_config(client, **overrides):
    payload = {
        "name": "resproute-test",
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
class TestResolveOpencodeResponses:
    def test_responses_family_hit(self, client):
        data = _make_config(client, name="resproute-hit", reasoning_effort="low")
        route = _resolve_opencode_responses(data["id"])
        assert route["api_url"] == "https://opencode.ai/zen/go/v1/responses"
        assert route["model"] == "muse-spark-test"
        assert route["headers"]["x-opencode-session"].startswith("lport-")
        assert route["effort"] == "low"

    def test_effort_unset_is_none(self, client):
        data = _make_config(client, name="resproute-noeffort")
        assert _resolve_opencode_responses(data["id"])["effort"] is None

    def test_non_responses_model_miss(self, client):
        data = _make_config(client, name="resproute-miss", model="some-chat-model")
        assert _resolve_opencode_responses(data["id"]) is None

    def test_non_opencode_provider_miss(self, client):
        data = _make_config(client, name="resproute-custom", provider="custom", model="muse-spark-x")
        assert _resolve_opencode_responses(data["id"]) is None

    def test_unknown_id_miss(self, client):
        assert _resolve_opencode_responses(999999) is None
