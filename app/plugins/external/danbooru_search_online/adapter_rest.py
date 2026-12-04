"""
adapter_rest.py — DanbooruSearchOnline REST API 适配器 (PluginBase 实现)

把外部 REST API 包装成 L-Port 标准插件节点。

外部端点:
  POST {base_url}/api/search  → TagSearchRequest → CandidateTagSet
  POST {base_url}/api/related → RelatedTagRequest → list[RelatedTag]

配置:
  DANBOORU_SEARCH_BASE_URL  外部服务地址 (默认 http://127.0.0.1:11111)
  DANBOORU_SEARCH_TIMEOUT   超时秒数 (默认 30)
"""

from __future__ import annotations

import os
import time
import asyncio
from typing import Any

import httpx
from pydantic import BaseModel, Field

import sys
from pathlib import Path
plugins_path = Path(__file__).resolve().parent.parent.parent
if str(plugins_path) not in sys.path:
    sys.path.insert(0, str(plugins_path))

from base import PluginBase, PluginMetadata, PluginParameterConfig

from .schemas import TagSearchRequest, CandidateTagSet, RelatedTagRequest, SafetyFilter, RetrievalConfig
from .normalizer import normalize_search_response, normalize_related_response, create_empty_result
from .risk_policy import assess_candidate_set, nsfw_prefilter


# ── Pydantic IO Schemas ─────────────────────────────────────────────────────

class SearchPluginInput(BaseModel):
    """检索插件输入 — 映射到 TagSearchRequest"""
    query: str = Field(
        description="自然语言查询 (中文推荐)。支持空格/逗号显式分隔概念",
        json_schema_extra={"portType": "text"}
    )
    search_mode: str = Field(
        default="scene",
        description="搜索模式",
        json_schema_extra={
            "portType": "enum",
            "options": [
                {"label": "完整画面 (自动分词)", "value": "scene"},
                {"label": "概念发散 (高召回)", "value": "explore"},
                {"label": "描述查词 (精确匹配)", "value": "describe"},
                {"label": "精确查词 (拼写纠错)", "value": "precise"},
            ]
        }
    )
    category_filter: str = Field(
        default="general",
        description="标签类别过滤",
        json_schema_extra={
            "portType": "enum",
            "options": [
                {"label": "全部 (通用+角色+作品)", "value": "all"},
                {"label": "通用特征", "value": "general"},
                {"label": "角色名", "value": "character"},
                {"label": "作品名", "value": "copyright"},
            ]
        }
    )
    top_k: int = Field(
        default=5, ge=1, le=160,
        description="每个分词的语义召回数量。精确查词建议20，发散探索建议80-160",
        json_schema_extra={"portType": "int", "minimum": 1, "maximum": 160}
    )
    limit: int = Field(
        default=80, ge=1, le=500,
        description="返回标签总数上限",
        json_schema_extra={"portType": "int", "minimum": 1, "maximum": 500}
    )
    popularity_weight: float = Field(
        default=0.15, ge=0.0, le=1.0,
        description="热度权重 (0=纯语义, 1=纯热度)",
        json_schema_extra={"portType": "float", "minimum": 0.0, "maximum": 1.0}
    )
    show_nsfw: bool = Field(
        default=False,
        description="保留字段，公开版固定关闭",
        json_schema_extra={"portType": "boolean"}
    )
    base_url: str = Field(
        default="",
        description="外部服务地址。留空使用环境变量 DANBOORU_SEARCH_BASE_URL 或默认值",
        json_schema_extra={"portType": "text"}
    )


class SearchPluginOutput(BaseModel):
    """检索插件输出 — 映射自 CandidateTagSet"""
    status: str = Field(description="执行状态: ok/timeout/error/unavailable", json_schema_extra={"portType": "text"})
    tags_string: str = Field(description="逗号分隔的标签字符串 (可直接用于 prompt)", json_schema_extra={"portType": "text"})
    candidates_json: str = Field(description="候选标签 JSON (完整 CandidateTagSet)", json_schema_extra={"portType": "json"})
    candidate_count: int = Field(default=0, description="候选标签数量", json_schema_extra={"portType": "int"})
    related_json: str = Field(default="[]", description="关联推荐 JSON", json_schema_extra={"portType": "json"})
    latency_ms: int = Field(default=0, description="外部调用延迟 (毫秒)", json_schema_extra={"portType": "int"})
    provenance_note: str = Field(default="", description="数据溯源摘要", json_schema_extra={"portType": "text"})


# ── Preset mapping ──────────────────────────────────────────────────────────

SEARCH_MODE_PRESETS = {
    "scene":    {"use_segmentation": True,  "top_k": 5,  "limit": 80, "popularity_weight": 0.15},
    "explore":  {"use_segmentation": True,  "top_k": 80, "limit": 80, "popularity_weight": 0.15},
    "describe": {"use_segmentation": False, "top_k": 20, "limit": 20, "popularity_weight": 0.15},
    "precise":  {"use_segmentation": False, "top_k": 10, "limit": 10, "popularity_weight": 0.15},
}


# ── Plugin ──────────────────────────────────────────────────────────────────

class DanbooruSearchRESTPlugin(PluginBase):
    """DanbooruSearchOnline REST 适配器插件

    把外部 DanbooruSearchOnline REST API 包装成 L-Port 可编排节点。
    所有候选标签 origin="external_plugin"，不写入 L-Port curated 数据。
    """

    @property
    def metadata(self) -> PluginMetadata:
        return PluginMetadata(
            name="danbooru_search_rest",
            display_name="DanbooruSearchOnline REST 标签检索",
            version="0.1.0",
            author="L-Port Adapter",
            description="通过 REST API 调用外部 DanbooruSearchOnline 服务进行语义标签检索。所有结果为外部候选，不写入 L-Port curated 词库。",
            tags=["external", "danbooru", "tag_search", "semantic", "retrieval"],
            category="plugin",
        )

    def get_input_schema(self) -> type[BaseModel]:
        return SearchPluginInput

    def get_output_schema(self) -> type[BaseModel]:
        return SearchPluginOutput

    def get_parameter_config(self) -> dict[str, PluginParameterConfig]:
        return {
            "query": PluginParameterConfig(
                pinnable=True, importance=10, default_pinned=True,
            ),
            "search_mode": PluginParameterConfig(
                pinnable=True, importance=7, default_pinned=False,
            ),
            "category_filter": PluginParameterConfig(
                pinnable=True, importance=5, default_pinned=False,
            ),
            "top_k": PluginParameterConfig(
                pinnable=True, importance=5, default_pinned=False,
            ),
            "limit": PluginParameterConfig(
                pinnable=True, importance=5, default_pinned=False,
            ),
            "popularity_weight": PluginParameterConfig(
                pinnable=True, importance=3, default_pinned=False, advanced=True,
            ),
            "show_nsfw": PluginParameterConfig(
                pinnable=True, importance=6, default_pinned=False,
            ),
            "base_url": PluginParameterConfig(
                pinnable=False, importance=2, default_pinned=False, advanced=True,
            ),
        }

    async def execute(self, inputs: dict[str, Any], context: dict[str, Any]) -> dict[str, Any]:
        import json

        query = inputs["query"]
        search_mode = inputs.get("search_mode", "scene")
        category = inputs.get("category_filter", "general")
        top_k = inputs.get("top_k", 5)
        limit = inputs.get("limit", 80)
        pop_weight = inputs.get("popularity_weight", 0.15)
        show_nsfw = False
        base_url = inputs.get("base_url", "").strip()

        # Resolve base URL
        if not base_url:
            base_url = os.environ.get(
                "DANBOORU_SEARCH_BASE_URL",
                "http://127.0.0.1:11111",
            ).rstrip("/")

        # Apply preset overrides
        preset = SEARCH_MODE_PRESETS.get(search_mode, SEARCH_MODE_PRESETS["scene"])
        use_seg = preset["use_segmentation"]
        if search_mode != "precise":
            top_k = preset["top_k"] if inputs.get("top_k", 5) == 5 else top_k

        # Map category
        cat_map = {"all": ["General", "Character", "Copyright"], "general": ["General"],
                   "character": ["Character"], "copyright": ["Copyright"]}
        target_cats = cat_map.get(category, ["General", "Character", "Copyright"])

        t0 = time.time()
        try:
            async with httpx.AsyncClient(timeout=30.0) as client:
                resp = await client.post(
                    f"{base_url}/api/search",
                    json={
                        "query": query,
                        "top_k": top_k,
                        "limit": limit,
                        "popularity_weight": pop_weight,
                        "show_nsfw": show_nsfw,
                        "use_segmentation": use_seg,
                        "target_categories": target_cats,
                    },
                )
                resp.raise_for_status()
                raw = resp.json()
        except httpx.TimeoutException:
            result = create_empty_result("", "timeout")
            return self._format_output(result, int((time.time() - t0) * 1000))
        except httpx.ConnectError:
            result = create_empty_result("", "unavailable")
            return self._format_output(result, int((time.time() - t0) * 1000))
        except Exception as e:
            result = create_empty_result("", "error")
            result.diagnostics.normalization_warnings.append(str(e))
            return self._format_output(result, int((time.time() - t0) * 1000))

        latency_ms = int((time.time() - t0) * 1000)
        result = normalize_search_response(raw, "", transport="rest", latency_ms=latency_ms)

        # Apply risk assessment
        result = assess_candidate_set(result)

        # Apply NSFW filter
        result.candidates = nsfw_prefilter(result.candidates, show_nsfw)
        result.tags_string = ", ".join(c.tag for c in result.candidates)

        return self._format_output(result, latency_ms)

    def _format_output(self, result: CandidateTagSet, latency_ms: int) -> dict[str, Any]:
        import json
        return {
            "status": result.status,
            "tags_string": result.tags_string,
            "candidates_json": result.model_dump_json(indent=2),
            "candidate_count": len(result.candidates),
            "related_json": json.dumps(
                [r.model_dump() for r in result.related_tags],
                ensure_ascii=False,
            ),
            "latency_ms": latency_ms,
            "provenance_note": (
                f"provider={result.provenance.provider}, "
                f"third_party_data={result.provenance.third_party_data}, "
                f"not_lport_owned={result.provenance.not_lport_owned_data}"
            ),
        }
