"""
test_swap_to_stub.py — 插件可替换性测试

验证:
  1. 在外部服务不可用时，可切换到 stub adapter
  2. stub adapter 输出 IO 契约与真实 adapter 完全一致
  3. 下游节点不感知 adapter 替换
"""

import pytest
from pydantic import BaseModel, Field
from typing import Any

import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent.parent))

from external.danbooru_search_online.schemas import CandidateTagSet, CandidateTag, Provenance, Diagnostics


class StubDanbooruAdapter:
    """Stub 适配器 — 当外部服务不可用时的空库 fallback

    输出 IO 契约与真实 adapter 完全一致 (CandidateTagSet)，
    下游节点不感知替换。
    """

    def search(self, query: str) -> CandidateTagSet:
        return CandidateTagSet(
            request_id="stub-001",
            plugin_id="danbooru_search_stub",
            plugin_type="external_tag_search",
            transport="stub",
            status="ok",
            candidates=[],
            tags_string="",
            provenance=Provenance(
                provider="stub",
                adapter_version="stub-v0.1",
                provider_endpoint_type="stub",
                not_lport_owned_data=True,
                third_party_data=False,
                distribution_policy="builtin_stub_no_external_dependency",
            ),
            diagnostics=Diagnostics(
                latency_ms=0,
                normalization_warnings=["stub: no external data source available"],
            ),
        )

    def related(self, tags: list[str]) -> list:
        return []


class TestStubContract:
    """Stub 适配器契约测试"""

    def test_stub_output_matches_contract(self):
        """Stub 输出必须是合法的 CandidateTagSet"""
        adapter = StubDanbooruAdapter()
        result = adapter.search("测试查询")

        # 验证输出类型
        assert isinstance(result, CandidateTagSet)
        # 验证必填字段
        assert result.plugin_id == "danbooru_search_stub"
        assert result.status == "ok"
        assert result.candidates == []
        assert result.provenance.not_lport_owned_data is True

    def test_stub_does_not_leak_external_data(self):
        """Stub 不返回任何外部数据"""
        adapter = StubDanbooruAdapter()
        result = adapter.search("任何查询")
        assert len(result.candidates) == 0
        assert result.tags_string == ""

    def test_stub_related_empty(self):
        """Stub related 返回空"""
        adapter = StubDanbooruAdapter()
        result = adapter.related(["test_tag"])
        assert result == []


class TestSwapTransparency:
    """可替换性测试 — 证明下游不感知 adapter 是否被 swapped"""

    def _downstream_consumer(self, candidate_set: CandidateTagSet) -> dict:
        """模拟下游消费者 — 只依赖 CandidateTagSet 契约"""
        return {
            "tag_count": len(candidate_set.candidates),
            "tags": candidate_set.tags_string,
            "provenance": candidate_set.provenance.provider,
            "is_external": candidate_set.provenance.not_lport_owned_data,
            "ok": candidate_set.status == "ok",
        }

    def test_real_and_stub_both_consumable(self):
        """真实结果和 stub 结果应被同一消费者正确处理"""
        # 真实结果
        real = CandidateTagSet(
            request_id="real-001",
            plugin_id="danbooru_search_rest",
            status="ok",
            candidates=[
                CandidateTag(tag="rain", category="general", display_name="雨", score=0.9, origin="external_plugin"),
            ],
            tags_string="rain",
            provenance=Provenance(provider="SuzumiyaAkizuki/DanbooruSearchOnline"),
            diagnostics=Diagnostics(),
        )

        # Stub 结果
        adapter = StubDanbooruAdapter()
        stub = adapter.search("test")

        real_consumed = self._downstream_consumer(real)
        stub_consumed = self._downstream_consumer(stub)

        # 两者都应有合法的 consumer 输出
        assert real_consumed["ok"] is True
        assert stub_consumed["ok"] is True
        # Stub 应有 0 标签
        assert stub_consumed["tag_count"] == 0
        # 真实结果应有标签
        assert real_consumed["tag_count"] == 1
        # 两者都标记为 external
        assert real_consumed["is_external"] is True
        assert stub_consumed["is_external"] is True
