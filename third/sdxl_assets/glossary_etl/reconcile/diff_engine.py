"""
diff_engine.py — 对账引擎: L-Port 现有词库 vs 第一方 reference

五路分流:
  S0_AUTO_PASS         — 双方一致，无需人工
  S1_AUTO_FIX_OBJECTIVE — 确定性可修 (deprecated/canonical/post_count/rating)
  S2_REVIEW_TRANSLATION — zh_gloss/alias 分歧
  S3_REVIEW_TAXONOMY    — 分类分歧
  S4_ENTITY_OR_DROP     — cat3/4/artist/meta 不进 visual glossary

每条分歧必须绑证据。
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Optional


# ── Result types ────────────────────────────────────────────────────────────

@dataclass
class ReconcileItem:
    """单条对账结果"""
    en: str
    issue_type: str = ""                  # translation_conflict|taxonomy_conflict|...
    queue: str = ""                        # S0|S1|S2|S3|S4
    current_lport: Optional[dict] = None   # L-Port curated 条目 (子集)
    reference_candidate: Optional[dict] = None  # 第一方 reference 条目 (子集)
    recommended_action: str = "keep"
    audit_required: bool = True
    priority: str = "P2"
    evidence: dict = field(default_factory=lambda: {
        "danbooru_evidence": {},
        "risk_flags": [],
    })


@dataclass
class ReconcileReport:
    """对账报告"""
    total_in_lport: int = 0
    total_in_reference: int = 0
    total_compared: int = 0
    queue_counts: dict = field(default_factory=lambda: {
        "S0_AUTO_PASS": 0,
        "S1_AUTO_FIX_OBJECTIVE": 0,
        "S2_REVIEW_TRANSLATION_CONFLICT": 0,
        "S3_REVIEW_TAXONOMY_CONFLICT": 0,
        "S4_ENTITY_OR_DROP": 0,
    })
    items: list[ReconcileItem] = field(default_factory=list)


# ── Engine ──────────────────────────────────────────────────────────────────

class DiffEngine:
    """对账引擎。

    输入:
      - lport_glossary: dict[str, dict]  # en → L-Port 词条
      - reference_tags: dict[str, dict]  # en → 第一方 reference
      - golden_set_keys: set[str]        # 黄金集中的 en 集合

    对 L-Port 中的每个 en:
      1. 查 reference 是否有匹配
      2. 五路分流判定
    """

    # 哪些字段的差异可以自动修
    AUTO_FIXABLE_FIELDS = {
        "canonical_en", "is_deprecated", "deprecated_to",
        "post_count", "rank", "danbooru_category", "danbooru_rating",
    }

    # 禁止自动修的字段
    NO_AUTO_FIX_FIELDS = {
        "zh_gloss", "zh_aliases", "lport_subcategory",
        "lport_safety_route", "renderer_allowed",
    }

    def __init__(
        self,
        lport_glossary: dict[str, dict],
        reference_tags: dict[str, dict],
        golden_set_keys: Optional[set[str]] = None,
    ):
        self._lport = lport_glossary
        self._reference = reference_tags
        self._golden = golden_set_keys or set()

    def run(self) -> ReconcileReport:
        report = ReconcileReport(
            total_in_lport=len(self._lport),
            total_in_reference=len(self._reference),
        )

        all_keys = set(self._lport.keys()) | set(self._reference.keys())
        report.total_compared = len(all_keys)

        for en in sorted(all_keys):
            item = self._reconcile_one(en)
            report.items.append(item)
            report.queue_counts[item.queue] += 1

        return report

    def _reconcile_one(self, en: str) -> ReconcileItem:
        lport_entry = self._lport.get(en)
        ref_entry = self._reference.get(en)

        # ── Case: only in L-Port ──
        if ref_entry is None:
            return self._handle_lport_only(en, lport_entry)

        # ── Case: only in reference ──
        if lport_entry is None:
            return self._handle_reference_only(en, ref_entry)

        # ── Case: both exist — classify ──
        return self._classify_diff(en, lport_entry, ref_entry)

    def _handle_lport_only(self, en: str, lport: dict) -> ReconcileItem:
        """L-Port 有，reference 无 → 可能为 L-Port 特有收录或 reference 未覆盖"""
        item = ReconcileItem(
            en=en,
            issue_type="missing_from_reference",
            queue="S0_AUTO_PASS",  # 保守: 不是分歧，不审
            current_lport=lport,
            reference_candidate=None,
            recommended_action="keep",
            audit_required=False,
            priority="P3",
        )
        return item

    def _handle_reference_only(self, en: str, ref: dict) -> ReconcileItem:
        """Reference 有，L-Port 无 → candidate 入库"""

        # Step 1: Check entity routing first
        danbooru_cat = ref.get("danbooru_category", "unknown")
        if danbooru_cat in ("artist", "copyright", "character", "meta"):
            return ReconcileItem(
                en=en,
                issue_type="entity_misroute",
                queue="S4_ENTITY_OR_DROP",
                current_lport=None,
                reference_candidate=ref,
                recommended_action="exact_only" if danbooru_cat in ("copyright", "character") else "drop",
                audit_required=True,
                priority="P0",
                evidence={"danbooru_evidence": {"danbooru_category": danbooru_cat}},
            )

        # Step 2: General (category 0) → candidate for visual glossary
        return ReconcileItem(
            en=en,
            issue_type="missing_from_lport",
            queue="S2_REVIEW_TRANSLATION_CONFLICT",  # 需人审翻译
            current_lport=None,
            reference_candidate=ref,
            recommended_action="modify",
            audit_required=True,
            priority="P2",
            evidence={
                "danbooru_evidence": {
                    "post_count": ref.get("post_count", 0),
                    "wiki_exists": ref.get("wiki_exists", False),
                    "wiki_grounding_level": ref.get("wiki_grounding_level", "none"),
                },
            },
        )

    def _classify_diff(self, en: str, lport: dict, ref: dict) -> ReconcileItem:
        """双方都存在 → 逐维度对比"""

        risk_flags: list[str] = []

        # ── S4 check: entity in visual glossary ──
        danbooru_cat = ref.get("danbooru_category", "unknown")
        if danbooru_cat in ("artist", "copyright", "character", "meta"):
            return ReconcileItem(
                en=en,
                issue_type="entity_misroute",
                queue="S4_ENTITY_OR_DROP",
                current_lport=lport,
                reference_candidate=ref,
                recommended_action="move",
                audit_required=True,
                priority="P0",
                evidence={
                    "danbooru_evidence": {"danbooru_category": danbooru_cat},
                    "risk_flags": ["entity_in_visual"],
                },
            )

        # ── S1 check: objective fixes ──
        # deprecated redirect
        if ref.get("is_deprecated"):
            return ReconcileItem(
                en=en,
                issue_type="deprecated_redirect",
                queue="S1_AUTO_FIX_OBJECTIVE",
                current_lport=lport,
                reference_candidate=ref,
                recommended_action="modify",
                audit_required=True,
                priority="P0",
                evidence={
                    "danbooru_evidence": {
                        "canonical_api_match": True,
                        "deprecated_api_match": True,
                    },
                    "risk_flags": [],
                },
            )

        # canonical spelling mismatch
        ref_canonical = ref.get("canonical_en", "")
        if ref_canonical and ref_canonical != en and ref_canonical != lport.get("en", ""):
            return ReconcileItem(
                en=en,
                issue_type="deprecated_redirect",
                queue="S1_AUTO_FIX_OBJECTIVE",
                current_lport=lport,
                reference_candidate=ref,
                recommended_action="modify",
                audit_required=True,
                priority="P0",
                evidence={
                    "danbooru_evidence": {
                        "canonical_api_match": False,
                        "canonical_api_value": ref_canonical,
                    },
                },
            )

        # ── S2 check: translation conflict ──
        translation_conflict = False
        ref_zh_gloss = ref.get("zh_gloss_candidate", "")
        lport_zh_gloss = lport.get("zh_gloss", "")
        if ref_zh_gloss and lport_zh_gloss and ref_zh_gloss != lport_zh_gloss:
            translation_conflict = True
            risk_flags.append("fallback_translation" if ref.get("source_trace", {}).get("translation") == "llm_fallback" else "")

        # alias difference
        ref_aliases = set(ref.get("zh_aliases_candidate", []))
        lport_aliases = set(lport.get("zh_aliases", []))
        alias_conflict = ref_aliases != lport_aliases if ref_aliases or lport_aliases else False

        # single char alias check
        for a in lport.get("zh_aliases", []):
            if len(a) == 1:
                risk_flags.append("single_char_alias")
                break

        if translation_conflict or alias_conflict:
            priority = "P1" if (ref.get("post_count", 0) > 10000) else "P2"
            # 过滤空 risk_flags
            clean_flags = [f for f in risk_flags if f]
            return ReconcileItem(
                en=en,
                issue_type="translation_conflict" if translation_conflict else "zh_alias_suboptimal",
                queue="S2_REVIEW_TRANSLATION_CONFLICT",
                current_lport=lport,
                reference_candidate=ref,
                recommended_action="modify",
                audit_required=True,
                priority=priority,
                evidence={
                    "danbooru_evidence": {
                        "wiki_exists": ref.get("wiki_exists"),
                        "wiki_grounding_level": ref.get("wiki_grounding_level"),
                    },
                    "risk_flags": clean_flags,
                },
            )

        # ── S3 check: taxonomy conflict ──
        ref_cat = ref.get("lport_category", "")
        ref_sub = ref.get("lport_subcategory", "")
        lport_cat = lport.get("category", "")
        lport_sub = lport.get("subcategory", "")
        if (ref_cat and lport_cat and ref_cat != lport_cat) or (ref_sub and lport_sub and ref_sub != lport_sub):
            return ReconcileItem(
                en=en,
                issue_type="taxonomy_conflict",
                queue="S3_REVIEW_TAXONOMY_CONFLICT",
                current_lport=lport,
                reference_candidate=ref,
                recommended_action="modify",
                audit_required=True,
                priority="P2",
                evidence={"danbooru_evidence": {}},
            )

        # ── S0: everything matches ──
        return ReconcileItem(
            en=en,
            issue_type="",
            queue="S0_AUTO_PASS",
            current_lport=lport,
            reference_candidate=ref,
            recommended_action="keep",
            audit_required=False,
            priority="P3",
            evidence={"danbooru_evidence": {}},
        )
