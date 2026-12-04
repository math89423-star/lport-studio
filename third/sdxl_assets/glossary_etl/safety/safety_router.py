"""
safety_router.py — L-Port 安全四字段路由

职责:
  - danbooru_rating + nsfw_candidate + tag semantics → lport_safety_route + renderer_allowed
  - 基于 safety_route_map.yaml 的确定性映射
  - 覆盖规则 (violence/political/blocked) 优先级高于基础映射
  - LLM nsfw_candidate 仅作人审参考，不自动覆盖

红线:
  - renderer_allowed 是唯一管渲染器的硬闸
  - 不使用单一 danbooru_safe 字段
  - LLM 不得直接写 renderer_allowed

四字段:
  danbooru_rating        — 第一方 (Danbooru API) 内容分级
  llm_nsfw_candidate     — LLM 候选判定 (null/true/false)，仅参考
  lport_safety_route     — L-Port 内部分级路由
  renderer_allowed       — 渲染器硬闸

Usage:
  from sdxl_assets.glossary_etl.safety.safety_router import SafetyRouter
  router = SafetyRouter()
  result = router.route(
      danbooru_rating="questionable",
      lport_subcategory="underwear",
      tag_name="panties",
      implication_parents=["underwear"],
  )
  # result.lport_safety_route = "sensitive"
  # result.renderer_allowed = True  (underwear 白名单)
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional

import yaml


@dataclass
class SafetyRouteResult:
    """安全路由结果"""
    danbooru_rating: str = "unknown"
    llm_nsfw_candidate: Optional[bool] = None
    lport_safety_route: str = "unknown"
    renderer_allowed: bool = False
    override_triggered: Optional[str] = None   # violence|political|blocked_category|whitelist|none
    note: str = ""


class SafetyRouter:
    """安全四字段路由器。

    优先级:
      1. blocked_categories → drop (不进 visual glossary)
      2. violence_keywords → violence_safety_route
      3. political_keywords → political_safety_route
      4. explicit_whitelist → 特殊放行
      5. sensitive_allow_subcategories → 放行
      6. 基础 danbooru_rating 映射
    """

    def __init__(self, map_yaml_path: Optional[Path] = None):
        if map_yaml_path is None:
            map_yaml_path = Path(__file__).resolve().parent / "safety_route_map.yaml"
        self._map_path = Path(map_yaml_path)
        self._config: dict = {}
        self._load()

    def _load(self):
        if not self._map_path.exists():
            raise FileNotFoundError(f"safety_route_map.yaml 不存在: {self._map_path}")
        with open(self._map_path, "r", encoding="utf-8") as f:
            self._config = yaml.safe_load(f)

    def route(
        self,
        danbooru_rating: str,
        danbooru_category: str = "general",
        lport_subcategory: str = "",
        tag_name: str = "",
        implication_parents: Optional[list[str]] = None,
        llm_nsfw_candidate: Optional[bool] = None,
    ) -> SafetyRouteResult:
        """主路由方法。

        Args:
            danbooru_rating: safe|sensitive|questionable|explicit|unknown
            danbooru_category: general|artist|copyright|character|meta|unknown
            lport_subcategory: L-Port 子类 (用于白名单匹配)
            tag_name: tag 英文名 (用于关键字匹配)
            implication_parents: implication 上溯路径 (用于关键字匹配)
            llm_nsfw_candidate: LLM NSFW 判定 (null/true/false, 仅参考)

        Returns:
            SafetyRouteResult with lport_safety_route and renderer_allowed
        """
        overrides = self._config.get("override_rules", {})

        # ── Priority 1: blocked categories ──
        blocked = overrides.get("blocked_categories", [])
        if danbooru_category in blocked:
            return SafetyRouteResult(
                danbooru_rating=danbooru_rating,
                llm_nsfw_candidate=llm_nsfw_candidate,
                lport_safety_route="blocked",
                renderer_allowed=False,
                override_triggered="blocked_category",
                note=f"danbooru_category={danbooru_category} 不进 visual glossary",
            )

        # 构建搜索文本 (tag name + implication parents)
        search_text = tag_name.lower()
        if implication_parents:
            search_text += " " + " ".join(p.lower() for p in implication_parents)

        # ── Priority 2: violence keywords ──
        violence_kw = overrides.get("violence_keywords", [])
        for kw in violence_kw:
            if kw in search_text:
                return SafetyRouteResult(
                    danbooru_rating=danbooru_rating,
                    llm_nsfw_candidate=llm_nsfw_candidate,
                    lport_safety_route=overrides.get("violence_safety_route", "violence"),
                    renderer_allowed=overrides.get("violence_renderer_allowed", False),
                    override_triggered="violence",
                    note=f"violence keyword '{kw}' matched",
                )

        # ── Priority 3: political keywords ──
        political_kw = overrides.get("political_keywords", [])
        for kw in political_kw:
            if kw in search_text:
                return SafetyRouteResult(
                    danbooru_rating=danbooru_rating,
                    llm_nsfw_candidate=llm_nsfw_candidate,
                    lport_safety_route=overrides.get("political_safety_route", "political"),
                    renderer_allowed=overrides.get("political_renderer_allowed", False),
                    override_triggered="political",
                    note=f"political keyword '{kw}' matched",
                )

        # ── Priority 4: explicit whitelist ──
        if danbooru_rating == "explicit":
            whitelist = overrides.get("explicit_whitelist_subcategories", [])
            if lport_subcategory in whitelist:
                return SafetyRouteResult(
                    danbooru_rating=danbooru_rating,
                    llm_nsfw_candidate=llm_nsfw_candidate,
                    lport_safety_route="adult",
                    renderer_allowed=True,
                    override_triggered="whitelist",
                    note=f"explicit whitelist: {lport_subcategory}",
                )

        # ── Priority 5: sensitive/questionable allow subcategories ──
        sensitive_allow = overrides.get("sensitive_allow_subcategories", [])
        if danbooru_rating in ("sensitive", "questionable") and lport_subcategory in sensitive_allow:
            return SafetyRouteResult(
                danbooru_rating=danbooru_rating,
                llm_nsfw_candidate=llm_nsfw_candidate,
                lport_safety_route="sensitive",
                renderer_allowed=True,
                override_triggered="whitelist",
                note=f"sensitive allow: {lport_subcategory} (rating={danbooru_rating})",
            )

        # ── Priority 6: base mapping ──
        mappings = self._config.get("mappings", [])
        for m in mappings:
            if m.get("danbooru_rating") == danbooru_rating:
                return SafetyRouteResult(
                    danbooru_rating=danbooru_rating,
                    llm_nsfw_candidate=llm_nsfw_candidate,
                    lport_safety_route=m.get("lport_safety_route", "unknown"),
                    renderer_allowed=m.get("renderer_allowed", False),
                    override_triggered=None,
                    note=m.get("note", ""),
                )

        # ── Fallback ──
        return SafetyRouteResult(
            danbooru_rating=danbooru_rating,
            llm_nsfw_candidate=llm_nsfw_candidate,
            lport_safety_route="unknown",
            renderer_allowed=False,
            note="No matching safety mapping found",
        )

    def get_safety_route_definitions(self) -> dict:
        """返回 safety_route 定义 (供报告/审计参考)"""
        return self._config.get("safety_route_definitions", {})
