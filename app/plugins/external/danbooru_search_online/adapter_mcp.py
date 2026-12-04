"""
adapter_mcp.py — DanbooruSearchOnline MCP 适配器 (PluginBase 实现)

通过 MCP Streamable HTTP 协议调用外部 search_tags / get_related_tags 工具。

意义: 证明 L-Port 可以调度标准化 MCP 工具协议，不绑定某个具体 API 形式。

外部 MCP 端点:
  https://sakizuki-danboorusearch.hf.space/mcp/mcp
  https://sakizuki-danboorusearchonline.ms.show/mcp/mcp

工具:
  search_tags       — 自然语言搜索标签
  get_related_tags  — 基于共现表查关联推荐
"""

from __future__ import annotations

import os
import time
import json
import asyncio
from typing import Any

from pydantic import BaseModel, Field

import sys
from pathlib import Path
plugins_path = Path(__file__).resolve().parent.parent.parent
if str(plugins_path) not in sys.path:
    sys.path.insert(0, str(plugins_path))

from base import PluginBase, PluginMetadata, PluginParameterConfig

from .schemas import TagSearchRequest, CandidateTagSet
from .normalizer import normalize_search_response, normalize_related_response, create_empty_result
from .risk_policy import assess_candidate_set, nsfw_prefilter


# ── MCP preset mapping ──────────────────────────────────────────────────────

SEARCH_MODE_MCP = {
    "scene":    "full_scene",
    "explore":  "concept_explore",
    "describe": "subject_describe",
    "precise":  "precise_lookup",
}

CATEGORY_MCP = {
    "all":       "all",
    "general":   "general",
    "character": "character",
    "copyright": "copyright",
}


# ── Pydantic IO ─────────────────────────────────────────────────────────────

class MCPSearchInput(BaseModel):
    """MCP 检索插件输入"""
    query: str = Field(description="自然语言查询 (中文推荐)", json_schema_extra={"portType": "text"})
    search_mode: str = Field(default="scene", description="搜索模式", json_schema_extra={
        "portType": "enum",
        "options": [
            {"label": "完整画面", "value": "scene"},
            {"label": "概念发散", "value": "explore"},
            {"label": "描述查词", "value": "describe"},
            {"label": "精确查词", "value": "precise"},
        ]
    })
    category_filter: str = Field(default="all", description="标签类别过滤", json_schema_extra={
        "portType": "enum",
        "options": [
            {"label": "全部", "value": "all"},
            {"label": "通用特征", "value": "general"},
            {"label": "角色名", "value": "character"},
            {"label": "作品名", "value": "copyright"},
        ]
    })
    show_nsfw: bool = Field(default=False, description="保留字段，公开版固定关闭", json_schema_extra={"portType": "boolean"})
    include_wiki: bool = Field(default=False, description="是否包含 Wiki 释义", json_schema_extra={"portType": "boolean"})
    mcp_url: str = Field(default="", description="MCP 端点 URL。留空使用环境变量或默认 HF Space", json_schema_extra={"portType": "text"})


class MCPSearchOutput(BaseModel):
    """MCP 检索插件输出"""
    status: str = Field(description="执行状态", json_schema_extra={"portType": "text"})
    tags_string: str = Field(description="逗号分隔标签字符串", json_schema_extra={"portType": "text"})
    candidates_json: str = Field(description="候选标签 JSON", json_schema_extra={"portType": "json"})
    candidate_count: int = Field(default=0, description="候选数量", json_schema_extra={"portType": "int"})
    latency_ms: int = Field(default=0, description="延迟(ms)", json_schema_extra={"portType": "int"})
    provenance_note: str = Field(description="溯源摘要", json_schema_extra={"portType": "text"})
    error_detail: str = Field(default="", description="错误详情", json_schema_extra={"portType": "text"})


# ── Plugin ──────────────────────────────────────────────────────────────────

class DanbooruSearchMCPPlugin(PluginBase):
    """DanbooruSearchOnline MCP 适配器插件

    通过 MCP Streamable HTTP 协议调用外部 search_tags 工具。
    证明 L-Port 可以调度标准化工具协议，不绑定具体 API 形式。
    """

    @property
    def metadata(self) -> PluginMetadata:
        return PluginMetadata(
            name="danbooru_search_mcp",
            display_name="DanbooruSearchOnline MCP 标签检索",
            version="0.1.0",
            author="L-Port Adapter",
            description="通过 MCP 协议调用外部 DanbooruSearchOnline search_tags 工具进行语义标签检索。所有结果为外部候选。",
            tags=["external", "danbooru", "mcp", "tag_search", "retrieval"],
            category="plugin",
        )

    def get_input_schema(self) -> type[BaseModel]:
        return MCPSearchInput

    def get_output_schema(self) -> type[BaseModel]:
        return MCPSearchOutput

    def get_parameter_config(self) -> dict[str, PluginParameterConfig]:
        return {
            "query": PluginParameterConfig(pinnable=True, importance=10, default_pinned=True),
            "search_mode": PluginParameterConfig(pinnable=True, importance=7, default_pinned=False),
            "category_filter": PluginParameterConfig(pinnable=True, importance=5, default_pinned=False),
            "show_nsfw": PluginParameterConfig(pinnable=True, importance=6, default_pinned=False),
            "include_wiki": PluginParameterConfig(pinnable=True, importance=4, default_pinned=False),
            "mcp_url": PluginParameterConfig(pinnable=False, importance=2, default_pinned=False, advanced=True),
        }

    async def execute(self, inputs: dict[str, Any], context: dict[str, Any]) -> dict[str, Any]:
        query = inputs["query"]
        search_mode = inputs.get("search_mode", "scene")
        category = inputs.get("category_filter", "all")
        show_nsfw = False
        include_wiki = inputs.get("include_wiki", False)
        mcp_url = inputs.get("mcp_url", "").strip()

        t0 = time.time()

        try:
            raw = await self._call_mcp_search(
                query=query,
                search_mode=search_mode,
                category=category,
                show_nsfw=show_nsfw,
                include_wiki=include_wiki,
                mcp_url=mcp_url,
            )
        except Exception as e:
            result = create_empty_result("", "error")
            result.diagnostics.normalization_warnings.append(f"MCP error: {e}")
            return {
                "status": "error",
                "tags_string": "",
                "candidates_json": result.model_dump_json(),
                "candidate_count": 0,
                "latency_ms": int((time.time() - t0) * 1000),
                "provenance_note": "MCP call failed",
                "error_detail": str(e),
            }

        latency_ms = int((time.time() - t0) * 1000)

        # Parse MCP response
        if isinstance(raw, str):
            try:
                raw = json.loads(raw)
            except json.JSONDecodeError:
                pass

        # MCP returns JSON string, parse it
        if isinstance(raw, str):
            result = create_empty_result("", "error")
            return {
                "status": "error",
                "tags_string": "",
                "candidates_json": result.model_dump_json(),
                "candidate_count": 0,
                "latency_ms": latency_ms,
                "provenance_note": "MCP returned non-JSON",
                "error_detail": "MCP response is not valid JSON",
            }

        result = normalize_search_response(raw, "", transport="mcp", latency_ms=latency_ms)
        result = assess_candidate_set(result)
        result.candidates = nsfw_prefilter(result.candidates, show_nsfw)
        result.tags_string = ", ".join(c.tag for c in result.candidates)

        return {
            "status": result.status,
            "tags_string": result.tags_string,
            "candidates_json": result.model_dump_json(indent=2),
            "candidate_count": len(result.candidates),
            "latency_ms": latency_ms,
            "provenance_note": (
                f"provider={result.provenance.provider}, "
                f"transport=mcp, "
                f"third_party_data={result.provenance.third_party_data}"
            ),
            "error_detail": "",
        }

    async def _call_mcp_search(
        self,
        query: str,
        search_mode: str,
        category: str,
        show_nsfw: bool,
        include_wiki: bool,
        mcp_url: str,
    ) -> Any:
        """通过 MCP Streamable HTTP 调用外部 search_tags 工具。

        实现策略:
          1. 尝试使用 mcp 库的 streamablehttp_client
          2. 不可用时降级为直接 HTTP POST (兼容 HF Space 冷启动)
        """
        mcp_mode = SEARCH_MODE_MCP.get(search_mode, "full_scene")
        mcp_cat = CATEGORY_MCP.get(category, "all")

        # Resolve MCP URL
        if not mcp_url:
            mcp_url = os.environ.get(
                "DANBOORU_MCP_URL",
                "https://sakizuki-danboorusearch.hf.space/mcp/mcp",
            )

        # Attempt MCP protocol
        try:
            from mcp import ClientSession
            from mcp.client.streamable_http import streamablehttp_client

            async with streamablehttp_client(mcp_url) as (read, write, _):
                async with ClientSession(read, write) as session:
                    await session.initialize()
                    result = await session.call_tool(
                        "search_tags",
                        arguments={
                            "query": query,
                            "search_mode": mcp_mode,
                            "category": mcp_cat,
                            "show_nsfw": show_nsfw,
                            "include_wiki": include_wiki,
                        },
                    )
                    # Extract content from MCP result
                    if result.content and len(result.content) > 0:
                        text = result.content[0].text
                        try:
                            return json.loads(text)
                        except json.JSONDecodeError:
                            return {"prompt": text, "results": []}
                    return {"results": []}

        except ImportError:
            # mcp library not installed — fallback to direct HTTP
            pass
        except Exception:
            # MCP protocol failed — fallback to direct HTTP
            pass

        # Fallback: direct HTTP POST to MCP endpoint
        import httpx
        async with httpx.AsyncClient(timeout=60.0) as client:
            resp = await client.post(
                mcp_url,
                json={
                    "jsonrpc": "2.0",
                    "method": "tools/call",
                    "params": {
                        "name": "search_tags",
                        "arguments": {
                            "query": query,
                            "search_mode": mcp_mode,
                            "category": mcp_cat,
                            "show_nsfw": show_nsfw,
                            "include_wiki": include_wiki,
                        },
                    },
                    "id": 1,
                },
            )
            resp.raise_for_status()
            data = resp.json()
            # Extract from JSON-RPC response
            result_content = data.get("result", {}).get("content", [])
            if result_content and len(result_content) > 0:
                text = result_content[0].get("text", "{}")
                try:
                    return json.loads(text)
                except json.JSONDecodeError:
                    return {"prompt": text, "results": []}
            return {"results": []}
