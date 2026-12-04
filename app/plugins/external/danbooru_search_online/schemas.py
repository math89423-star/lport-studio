"""
schemas.py — DanbooruSearchOnline 外部插件 IO Schema

遵循 L-Port 插件 IO 契约:
  - TagSearchRequest: 输入契约
  - CandidateTagSet: 输出契约
  - RelatedTagRequest: 关联推荐输入

所有候选 tag 必须 origin="external_plugin"，不得标 lport_curated。
"""

from __future__ import annotations

from pydantic import BaseModel, Field
from typing import Optional
from uuid import uuid4


# ── Input ───────────────────────────────────────────────────────────────────

class SafetyFilter(BaseModel):
    """安全过滤配置"""
    show_nsfw: bool = Field(default=False, description="是否显示 NSFW 标签")
    allow_sensitive: bool = Field(default=False, description="是否允许敏感内容")


class RetrievalConfig(BaseModel):
    """检索参数配置"""
    use_segmentation: bool = Field(default=True, description="是否启用智能分词")
    top_k: int = Field(default=5, ge=1, le=160, description="每个分词的语义召回数量")
    limit: int = Field(default=80, ge=1, le=500, description="返回标签总数上限")
    popularity_weight: float = Field(default=0.15, ge=0.0, le=1.0, description="热度权重 (0=纯语义, 1=纯热度)")


class TagSearchRequest(BaseModel):
    """外部标签检索插件输入契约"""
    request_id: str = Field(
        default_factory=lambda: str(uuid4()),
        description="请求唯一标识"
    )
    plugin_id: str = Field(default="danbooru_search_online", description="插件标识")
    query: str = Field(description="自然语言查询 (中文推荐)")
    language: str = Field(default="zh", description="查询语言", json_schema_extra={
        "options": [{"label": "中文", "value": "zh"}, {"label": "English", "value": "en"}]
    })
    model_family: str = Field(default="sdxl", description="目标模型族")
    search_mode: str = Field(default="scene", description="搜索模式", json_schema_extra={
        "options": [
            {"label": "完整画面", "value": "scene"},
            {"label": "概念发散", "value": "explore"},
            {"label": "描述查词", "value": "describe"},
            {"label": "精确查词", "value": "precise"},
        ]
    })
    category_filter: list[str] = Field(
        default=["general", "character", "copyright"],
        description="标签类别过滤: general/character/copyright"
    )
    safety: SafetyFilter = Field(default_factory=SafetyFilter, description="安全过滤")
    retrieval: RetrievalConfig = Field(default_factory=RetrievalConfig, description="检索参数")
    provenance_required: bool = Field(default=True, description="是否要求溯源标记")


# ── Output ──────────────────────────────────────────────────────────────────

class CandidateTag(BaseModel):
    """单条候选标签"""
    tag: str = Field(description="Danbooru 规范标签名 (下划线格式)")
    category: str = Field(description="标签类别: general/character/copyright")
    display_name: str = Field(description="中文显示名")
    score: float = Field(default=0.0, description="语义匹配分数")
    rank: int = Field(default=0, description="排序位置 (1-indexed)")
    source_query: str = Field(default="", description="命中此标签的查询分词")
    nsfw: bool = Field(default=False, description="是否为 NSFW 标签")
    origin: str = Field(default="external_plugin", description="数据来源标记")
    risk_flags: list[str] = Field(default_factory=list, description="风险标记")
    wiki_hint: str = Field(default="", description="标签 Wiki 释义摘要 (如有)")


class RelatedTag(BaseModel):
    """共现关联标签"""
    tag: str = Field(description="关联标签名")
    display_name: str = Field(default="", description="中文显示名")
    origin: str = Field(default="external_plugin", description="数据来源标记")
    relation_type: str = Field(default="cooccurrence", description="关联类型")
    source_tags: list[str] = Field(default_factory=list, description="触发此推荐的种子标签")
    cooc_score: float = Field(default=0.0, description="归一化共现分数 [0,1]")


class Provenance(BaseModel):
    """数据溯源信息"""
    provider: str = Field(default="SuzumiyaAkizuki/DanbooruSearchOnline")
    adapter_version: str = Field(default="lport-adapter-v0.1")
    provider_endpoint_type: str = Field(default="rest")
    not_lport_owned_data: bool = Field(default=True)
    third_party_data: bool = Field(default=True)
    distribution_policy: str = Field(default="dev_demo_only_not_bundled")


class Diagnostics(BaseModel):
    """诊断信息"""
    latency_ms: int = Field(default=0, description="外部调用延迟 (毫秒)")
    timeout: bool = Field(default=False, description="是否超时")
    raw_response_saved: bool = Field(default=False, description="是否保存原始响应")
    normalization_warnings: list[str] = Field(default_factory=list, description="归一化警告")


class CandidateTagSet(BaseModel):
    """外部标签检索插件输出契约"""
    request_id: str = Field(default="", description="对应请求 ID")
    plugin_id: str = Field(default="danbooru_search_online", description="插件标识")
    plugin_type: str = Field(default="external_tag_search", description="插件类型")
    transport: str = Field(default="rest", description="传输方式: rest/mcp")
    status: str = Field(default="ok", description="执行状态: ok/timeout/error/unavailable")
    candidates: list[CandidateTag] = Field(default_factory=list, description="候选标签列表")
    tags_string: str = Field(default="", description="逗号分隔的标签字符串 (可直接用于 prompt)")
    related_tags: list[RelatedTag] = Field(default_factory=list, description="共现关联推荐")
    provenance: Provenance = Field(default_factory=Provenance, description="数据溯源")
    diagnostics: Diagnostics = Field(default_factory=Diagnostics, description="诊断信息")


# ── Related Request ─────────────────────────────────────────────────────────

class RelatedTagRequest(BaseModel):
    """关联推荐请求"""
    request_id: str = Field(default_factory=lambda: str(uuid4()), description="请求标识")
    tags: list[str] = Field(description="种子标签列表 (Danbooru 英文名)")
    limit: int = Field(default=20, ge=1, le=200, description="返回上限")
    show_nsfw: bool = Field(default=False, description="是否包含 NSFW")
