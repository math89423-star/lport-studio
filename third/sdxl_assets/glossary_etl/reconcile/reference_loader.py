"""
reference_loader.py — 第一方 Danbooru reference 加载/构建器

职责:
  - 从 CanonicalResolver 批量构建 reference_tags
  - 输出标准化 dict 供 diff_engine 消费
  - 每条 reference 必须包含 source_trace
"""

from __future__ import annotations

from pathlib import Path
from typing import Optional

from sdxl_assets.glossary_etl.sources.danbooru_client import DanbooruClient
from sdxl_assets.glossary_etl.normalize.canonical_resolver import CanonicalResolver
from sdxl_assets.glossary_etl.normalize.tag_name_normalizer import normalize_tag_name
from sdxl_assets.glossary_etl.classify.implication_walker import ImplicationWalker
from sdxl_assets.glossary_etl.classify.taxonomy_mapper import TaxonomyMapper
from sdxl_assets.glossary_etl.safety.safety_router import SafetyRouter


def build_reference(
    tag_names: list[str],
    client: DanbooruClient,
    taxonomy_mapper: Optional[TaxonomyMapper] = None,
    safety_router: Optional[SafetyRouter] = None,
    implication_walker: Optional[ImplicationWalker] = None,
) -> dict[str, dict]:
    """从 tag name 列表构建 reference_tags dict。

    对每个 tag:
      1. CanonicalResolver → 获取 API 真值
      2. ImplicationWalker → 上溯 root tags
      3. TaxonomyMapper → root → L-Port category/subcategory
      4. SafetyRouter → safety_route + renderer_allowed

    Args:
        tag_names: Danbooru tag 名列表
        client: Danbooru API 客户端
        taxonomy_mapper: 若 None 则创建默认实例
        safety_router: 若 None 则创建默认实例
        implication_walker: 若 None 则创建默认实例

    Returns:
        {en: reference_dict} 映射
    """
    if taxonomy_mapper is None:
        taxonomy_mapper = TaxonomyMapper()
    if safety_router is None:
        safety_router = SafetyRouter()
    if implication_walker is None:
        implication_walker = ImplicationWalker(client)

    resolver = CanonicalResolver(client)
    reference: dict[str, dict] = {}

    # 去重
    tag_names = list(set(normalize_tag_name(t) for t in tag_names))

    for i, raw_en in enumerate(tag_names):
        if (i + 1) % 100 == 0:
            print(f"  [ReferenceLoader] {i+1}/{len(tag_names)} ...")

        resolved = resolver.resolve(raw_en)
        if resolved is None:
            continue

        en = resolved.effective_en
        if en in reference:
            continue

        # Implication walk
        roots = implication_walker.get_roots_batch([en]).get(en, [en])

        # Taxonomy
        tax_result = taxonomy_mapper.map_from_implications(roots, en)

        # Safety
        safety_result = safety_router.route(
            danbooru_rating=resolved.danbooru_rating,
            danbooru_category=resolved.danbooru_category,
            lport_subcategory=tax_result.subcategory,
            tag_name=en,
            implication_parents=roots if roots != [en] else None,
        )

        reference[en] = {
            "en": en,
            "canonical_en": resolved.canonical_en,
            "is_deprecated": resolved.is_deprecated,
            "deprecated_to": resolved.deprecated_to,
            "post_count": resolved.post_count,
            "danbooru_category": resolved.danbooru_category,
            "danbooru_rating": resolved.danbooru_rating,
            "wiki_exists": resolved.wiki_exists,
            "wiki_grounding_level": resolved.wiki_grounding_level,
            "other_names_zh_candidates": resolved.other_names_zh_candidates,
            "implication_parents": roots,
            "lport_category": tax_result.category,
            "lport_subcategory": tax_result.subcategory,
            "zh_gloss_candidate": resolved.other_names_zh_candidates[0] if resolved.other_names_zh_candidates else "",
            "zh_aliases_candidate": resolved.other_names_zh_candidates[1:5] if len(resolved.other_names_zh_candidates) > 1 else [],
            "tier_candidate": _derive_tier(resolved.post_count),
            "lport_safety_route": safety_result.lport_safety_route,
            "renderer_allowed": safety_result.renderer_allowed,
            "source_trace": {
                "canonical": "danbooru_api",
                "translation": "other_names_grounded" if resolved.other_names_zh_candidates else "none",
                "classification": tax_result.confidence,
                "safety": "danbooru_rating",
            },
        }

    print(f"[ReferenceLoader] Built {len(reference)} reference entries from {len(tag_names)} tag names")
    return reference


def _derive_tier(post_count: int) -> str:
    """从 post_count 推导 tier 候选"""
    if post_count >= 50000:
        return "core"
    elif post_count >= 5000:
        return "common"
    elif post_count >= 100:
        return "longtail"
    else:
        return "entity"
