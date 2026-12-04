"""联网搜索工具 — 双后端，根据用户代理开关自动路由。

代理 ON  → SearXNG（容器内走 Clash 代理，Google/Wikipedia 等国际网站）
代理 OFF → DuckDuckGo 直连（不走代理，Bing 等国内可访问来源）

开关由前端 设置 → AI 配置 → 联网搜索代理 控制，持久化在 system_settings 表。

架构约定:
  - search_proxy_enabled: 控制 SearXNG/DDG 路由（本模块唯一消费的 DB 设置）
  - search_proxy_url: 不在此消费。代理地址由 settings_search API 同步写入
    SearXNG 的 settings.yml 并重启容器（SearXNG 属外部基础设施，
    本项目不持有配置文件，路径见 LPORT_SEARXNG_SETTINGS）
  - SEARXNG_BASE: SearXNG 服务地址，从环境变量 LPORT_SEARXNG_URL 读取，
    默认 http://localhost:8090
"""

from __future__ import annotations

import os
from pydantic import BaseModel, Field
from langchain_core.tools import tool

from src.utils.logger import global_logger

SEARXNG_BASE = os.environ.get("LPORT_SEARXNG_URL", "http://localhost:8090")
MAX_RESULTS = 5
SEARCH_TIMEOUT = 15


class WebSearchInput(BaseModel):
    """联网搜索工具入参"""
    query: str = Field(description="搜索查询词，英文关键词优先，最多 8 个词")


# ── 代理开关 ──

def _is_proxy_enabled() -> bool:
    """从 system_settings 表读取用户是否开启了搜索代理。"""
    try:
        from src.models.system_setting import SystemSetting
        row = SystemSetting.query.filter_by(key="search_proxy_enabled").first()
        if row and row.value == "true":
            return True
        return False
    except Exception:
        return False


# ── 后端 1: SearXNG（代理）──

def _search_searxng(query: str) -> list[dict[str, str]]:
    """通过本地 SearXNG 实例聚合搜索。"""
    import requests

    resp = requests.get(
        f"{SEARXNG_BASE}/search",
        params={"q": query, "format": "json", "categories": "general"},
        timeout=SEARCH_TIMEOUT,
    )
    resp.raise_for_status()
    body = resp.json()
    results = body.get("results", [])[:MAX_RESULTS]

    # 检测所有引擎均不可达 → 抛异常触发降级到 DDG 直连
    unresponsive = body.get("unresponsive_engines", [])
    if unresponsive and not results:
        engine_names = [e[0] if isinstance(e, list) else str(e) for e in unresponsive]
        raise RuntimeError(
            f"所有搜索引擎不可达 ({len(unresponsive)} 个: {', '.join(engine_names[:5])}...)"
        )

    return [
        {
            "title": r.get("title", ""),
            "url": r.get("url", ""),
            "snippet": r.get("content", ""),
        }
        for r in results
    ]


# ── 后端 2: DuckDuckGo 直连（无代理）──

def _search_ddg_direct(query: str) -> list[dict[str, str]]:
    """DuckDuckGo 直连搜索，不走代理。"""
    from duckduckgo_search import DDGS

    with DDGS() as ddgs:
        results = list(ddgs.text(query, max_results=MAX_RESULTS))
        return [
            {
                "title": r.get("title", ""),
                "url": r.get("href", ""),
                "snippet": r.get("body", ""),
            }
            for r in results
        ]


# ── 结构化搜索结果 ──

from dataclasses import dataclass, field


@dataclass
class WebSearchResult:
    """联网搜索的返回体 — 同时包含 LLM 可读文本和结构化条目。

    __str__() 返回格式化文本（供 LLM 消费），.items 保留原始结构化数据
    （供前端渲染可展开卡片）。chat_with_tools 通过 isinstance 检测此类型
    并将 .items 汇总到 ChatResult.search_results。
    """
    formatted: str
    items: list[dict[str, str]] = field(default_factory=list)

    def __str__(self) -> str:
        return self.formatted


# ── 格式化 ──

def _format_results(results: list[dict[str, str]], backend: str) -> WebSearchResult:
    """格式化搜索结果为 LLM 可读文本 + 结构化条目。"""
    if not results:
        return WebSearchResult(
            formatted=f"（{backend} 未找到搜索结果。请检查网络或尝试切换代理开关。）",
        )

    lines = []
    items: list[dict[str, str]] = []
    for i, r in enumerate(results, 1):
        snippet = (r.get("snippet") or "").replace("\n", " ")[:300]
        lines.append(f"{i}. **{r.get('title', '?')}**\n   URL: {r.get('url', '')}\n   > {snippet}")
        items.append({
            "title": r.get("title", "?"),
            "url": r.get("url", ""),
            "snippet": snippet,
        })

    return WebSearchResult(formatted="\n\n".join(lines), items=items)


# ── 工具定义 ──

@tool(args_schema=WebSearchInput)
def web_search(query: str) -> str:
    """联网搜索互联网上的最新信息。当需要事实核查、查资料、或管线资产库中没有所需信息时使用。"""
    use_proxy = _is_proxy_enabled()
    backend = "SearXNG（代理）" if use_proxy else "DuckDuckGo（直连）"

    try:
        global_logger.info(f"[WebSearch] {backend} 搜索: `{query}`")

        if use_proxy:
            results = _search_searxng(query)
        else:
            results = _search_ddg_direct(query)

        global_logger.info(f"[WebSearch] `{query}` -> {len(results)} 结果 ({backend})")
        return _format_results(results, backend)

    except Exception as e:
        global_logger.error(f"[WebSearch] {backend} 搜索失败: {e}")

        # SearXNG 挂了 → 降级到直连 DDG
        if use_proxy:
            try:
                global_logger.info(f"[WebSearch] SearXNG 不可用，降级到直连 DDG")
                results = _search_ddg_direct(query)
                return _format_results(results, "DuckDuckGo（降级直连）")
            except Exception as e2:
                global_logger.error(f"[WebSearch] 降级直连也失败: {e2}")

        error_msg = str(e)[:200]
        return WebSearchResult(formatted=(
            f"搜索失败：{error_msg}\n\n"
            + ("请检查 SearXNG 容器是否正常运行（docker ps | grep searxng）"
               "以及代理配置是否正确。" if use_proxy
               else "直连 DuckDuckGo 失败，可能网络受限。请尝试在系统设置中开启搜索代理。")
        ))


# ── 工具注册 ──
# PIPELINE_CHAT_TOOLS 已移至 __init__.py 统一管理。
# 外部引用: from src.services.ai.tools import PIPELINE_CHAT_TOOLS
