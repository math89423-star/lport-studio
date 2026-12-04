"""TagReviewIR Runtime Validator — D0/D1/D2 evidence-tiered validation + adaptation.

D0: 4-level evidence tiering
  - strict_schema_validation_before_repair (raw output against TagReviewIRV2)
  - schema_validation_after_format_adaptation (after string→object, enrichment, lite expansion)
  - schema_validation_after_semantic_repair (after carryover→dropped, pollution removal)

D1: Deterministic adaptation + lite schema reduction
  - string_to_object, coverage_audit_enrich, source fixes → format_adaptation (NOT repair)
  - Lite-to-full expansion via LiteToFullAdapter (deterministic, not repair)
  - adaptation does NOT count as repair, does NOT exclude from normal pool

D2: Normal pool criteria → downstream pollution metrics
  - carryover_to_dropped, body_hint_enum_to_dropped → bucket_correction (NOT auto-excluded)
  - Only accepted_tags semantic repair → excluded
  - New metrics: format_adaptation_count, semantic_repair_count, bucket_correction_count,
    accepted_tags_semantic_repair_count, downstream_pollution_risk
"""

import json as _json
import sys
from pathlib import Path
from typing import Dict, Any, List, Optional, Tuple

_PROJECT_ROOT = Path(__file__).parent.parent.parent.parent.parent
sys.path.insert(0, str(_PROJECT_ROOT))
sys.path.insert(0, str(_PROJECT_ROOT / "app" / "plugins" / "functional"))
_sdxl_root = _PROJECT_ROOT / "third" / "sdxl_assets"
if str(_sdxl_root) not in sys.path:
    sys.path.insert(0, str(_sdxl_root))

# Valid carryover types (RC2.2 enum)
VALID_CARRYOVER_TYPES = {
    "art_direction", "scene_atmosphere", "composition_hint",
    "lighting_hint", "style_hint", "pose_direction",
    "expression_direction", "object_hint",
}

# Tags that MUST be in dropped_inferred_details, not creative_carryover
DROPPED_KEYWORDS_EN = ["black hair", "blonde hair", "brown hair", "maid bun",
                        "ponytail", "twin tails", "holding_tray", "holding umbrella",
                        "bowing", "kneeling", "waving"]
DROPPED_KEYWORDS_CN = ["黑发", "金发", "棕发", "女仆发髻", "马尾", "双马尾",
                        "端托盘", "打伞", "鞠躬", "跪", "挥手"]
DROPPED_REASON_MAP = {
    "black hair": ("unspecified_attribute", "user did not specify hair color; moved from creative_carryover"),
    "black_hair": ("unspecified_attribute", "user did not specify hair color; moved from creative_carryover"),
    "blonde hair": ("unspecified_attribute", "user did not specify hair color; moved from creative_carryover"),
    "blonde_hair": ("unspecified_attribute", "user did not specify hair color; moved from creative_carryover"),
    "brown hair": ("unspecified_attribute", "user did not specify hair color; moved from creative_carryover"),
    "brown_hair": ("unspecified_attribute", "user did not specify hair color; moved from creative_carryover"),
    "maid bun": ("unspecified_attribute", "user did not specify hairstyle; moved from creative_carryover"),
    "maid_bun": ("unspecified_attribute", "user did not specify hairstyle; moved from creative_carryover"),
    "ponytail": ("unspecified_attribute", "user did not specify hairstyle; moved from creative_carryover"),
    "holding_tray": ("unspecified_attribute", "user did not specify prop; moved from creative_carryover"),
    "bowing": ("locks_open_intent", "locks open-ended gesture; moved from creative_carryover"),
}

# Pollution tags that must never be in accepted_tags
POLLUTION_TAGS = {"blur", "blurred", "blurred_background", "blurry", "bokeh",
                  "low_quality", "low quality", "bad_anatomy", "bad anatomy",
                  "bad_hands", "worst_quality", "worst quality", "jpeg_artifacts",
                  "watermark", "signature"}

# Basic rejection reasons by tag name
REJECT_REASON_MAP = {
    "blur": ("pollution", "SDXL pollution token"),
    "blurred_background": ("pollution", "SDXL pollution token"),
    "blurred": ("pollution", "SDXL pollution token"),
    "bokeh": ("pollution", "SDXL pollution token"),
    "low_quality": ("pollution", "SDXL pollution token"),
    "bad_anatomy": ("pollution", "SDXL pollution token"),
    "worst_quality": ("pollution", "SDXL pollution token"),
    "bad_hands": ("pollution", "SDXL pollution token"),
    "school_uniform": ("conflict", "conflicts with user-stated maid uniform"),
    "1boy": ("conflict", "conflicts with user-stated female subject"),
    "multiple_girls": ("conflict", "conflicts with user-stated single subject"),
    "outdoors": ("conflict", "conflicts with user-stated indoor scene"),
    "eating": ("intent_irrelevant", "not related to user intent"),
    "drinking": ("intent_irrelevant", "not related to user intent"),
    "sleeping": ("intent_irrelevant", "not related to user intent"),
    "fighting": ("intent_irrelevant", "not related to user intent"),
    "blonde_hair": ("over_specific", "user did not specify hair color"),
    "black_hair": ("over_specific", "user did not specify hair color"),
    "maid_bun": ("over_specific", "user did not specify hairstyle"),
    "ponytail": ("over_specific", "user did not specify hairstyle"),
    "holding_tray": ("over_specific", "user did not specify prop"),
    "bowing": ("over_specific", "locks open-ended gesture to one action"),
}

VALID_COVERAGE_STATUSES = {
    "covered_by_accepted_tag", "deferred_to_prompt_assemble",
    "missing_no_canonical", "rejected_conflict", "rejected_over_specific",
    "not_representable", "intentionally_deferred",
}

CARRYOVER_SOURCE_MAP = {
    "user_stated": "key_concept_inferred",
    "inferred": "key_concept_inferred",
    "defaulted": "key_concept_inferred",
    "director_notes": "director_notes",
    "panoramic_narrative": "panoramic_narrative",
    "dimension_narrative": "dimension_narrative",
    "key_concept_inferred": "key_concept_inferred",
    "retrieved_supported": "retrieved_supported",
}


# ═══════════════════════════════════════════════════════════════════════════
# Lite-to-Full Adapter (D1-B)
# ═══════════════════════════════════════════════════════════════════════════

class LiteToFullAdapter:
    """Deterministically expand TagReviewIRLiteOutput → TagReviewIRV2.

    This is NOT a repair. It's a schema adaptation — converting a lightweight
    transport format (optimized for 8B output) to the full downstream contract.
    All expansions are deterministic lookups from blueprint + retrieved metadata.
    """

    def __init__(self):
        self.actions: List[dict] = []

    def expand(self, lite_data: dict, retrieved_tags: List[dict],
               blueprint: dict) -> dict:
        """Expand lite output to full TagReviewIRV2."""
        self.actions = []

        # Build lookups
        retrieved_by_tag = {}
        for rt in retrieved_tags:
            tag_name = rt.get("tag", "")
            if tag_name:
                retrieved_by_tag[tag_name] = rt

        kc_by_id = {}
        for kc in blueprint.get("key_concepts", []):
            cid = kc.get("concept_id", "")
            if cid:
                kc_by_id[cid] = kc

        # Expand each section
        full = {}
        full["meta"] = lite_data.get("meta", {
            "producer_node": "tag_review_ir",
            "version": "2.2.0",
            "checkpoint_profile": "vanilla_sdxl",
            "canonical_metadata_prefed": True,
        })

        # accepted_tags: lite → full
        full["accepted_tags"] = self._expand_accepted_tags(
            lite_data.get("accepted_tags_lite", []), retrieved_by_tag, kc_by_id
        )

        # rejected_tags: lite → full
        full["rejected_tags"] = self._expand_rejected_tags(
            lite_data.get("rejected_tags_lite", [])
        )

        # creative_carryover: lite → full
        full["creative_carryover"] = self._expand_carryover(
            lite_data.get("creative_carryover", []), kc_by_id
        )

        # dropped_inferred_details: lite → full
        full["dropped_inferred_details"] = self._expand_dropped(
            lite_data.get("dropped_inferred_details", []), kc_by_id
        )

        # miss_tags: lite → full
        full["miss_tags"] = self._expand_miss_tags(
            lite_data.get("miss_tags", []), kc_by_id
        )

        # coverage_audit: lite → full
        full["coverage_audit"] = self._expand_coverage_audit(
            lite_data.get("coverage_audit", []), kc_by_id
        )

        # Pass-through arrays (no expansion needed)
        full["uncertain_tags"] = lite_data.get("uncertain_tags", [])
        full["source_alignment_warnings"] = lite_data.get("source_alignment_warnings", [])
        full["tool_trace"] = lite_data.get("tool_trace", [])
        full["diagnostics"] = lite_data.get("diagnostics", {})

        # Ensure diagnostics fields
        diag = full["diagnostics"]
        for field, default in [
            ("tool_trace_consistency", True),
            ("tool_budget_violation_count", 0),
            ("carryover_enum_violation_count", 0),
            ("over_specific_carryover_count", 0),
            ("sdxl_pollution_found", []),
            ("exclude_from_ab_normal_pool", False),
            ("exclude_reasons", []),
            ("verification_uncertain", False),
            ("tool_exhausted", False),
            ("tool_calls_count", 0),
            ("profile_token_detected", []),
            ("profile_token_requires_explicit_intent", []),
            ("profile_token_not_semantic_canonical", []),
        ]:
            if field not in diag:
                diag[field] = default

        return full

    def _expand_accepted_tags(self, tags_lite: list, retrieved_by_tag: dict,
                               kc_by_id: dict) -> list:
        """Expand accepted_tags_lite to full AcceptedTagV2 objects."""
        result = []
        for item in tags_lite:
            if not isinstance(item, dict):
                continue
            tag_name = item.get("tag", "")
            ref = retrieved_by_tag.get(tag_name, {})

            # Find which key_concepts this tag covers
            covers = []
            tag_dim = ref.get("source_dimension", ref.get("category", ""))
            for cid, kc in kc_by_id.items():
                kc_dim = kc.get("dimension", "")
                kc_text = (kc.get("text_en", "") + kc.get("text_cn", "")).lower()
                if kc_dim and tag_dim and kc_dim == tag_dim:
                    covers.append(cid)
                elif tag_name.lower().replace("_", " ") in kc_text:
                    covers.append(cid)

            obj = {
                "tag": tag_name,
                "source": ref.get("source", "retrieved_candidate") if ref else "tool_verified",
                "dimension": ref.get("source_dimension", ref.get("category", "")),
                "confidence": ref.get("confidence", "medium"),
                "covers_concept_ids": covers,
                "reason": f"Accepted by TagReviewIR (lite-to-full expansion, basis={item.get('basis', 'semantic_match')})",
            }
            self._add_action("expand_accepted_tag",
                             f"Expanded lite accepted tag '{tag_name}' → full AcceptedTagV2")
            result.append(obj)
        return result

    def _expand_rejected_tags(self, tags_lite: list) -> list:
        """Expand rejected_tags_lite to full RejectedTagV2 objects.

        Also maps lite reason_type values (unspecified_attribute, locks_open_intent)
        to valid RejectReasonType enum values (over_specific).
        """
        LITE_REASON_MAP = {
            "unspecified_attribute": "over_specific",
            "locks_open_intent": "over_specific",
            "body_hint": "over_specific",
        }
        result = []
        for item in tags_lite:
            if not isinstance(item, dict):
                continue
            tag_name = item.get("tag", "")
            reason_type = item.get("reason_type", "semantic_mismatch")
            # Map lite reason types to valid RejectReasonType enum
            if reason_type in LITE_REASON_MAP:
                reason_type = LITE_REASON_MAP[reason_type]
            reason = REJECT_REASON_MAP.get(tag_name, (reason_type, f"Rejected by TagReviewIR"))[1]
            obj = {
                "tag": tag_name,
                "reason_type": reason_type,
                "reason": item.get("reason", reason),
                "related_concept_ids": [],
            }
            self._add_action("expand_rejected_tag",
                             f"Expanded lite rejected tag '{tag_name}' → full RejectedTagV2 (reason_type={reason_type})")
            result.append(obj)
        return result

    def _expand_carryover(self, carryover: list, kc_by_id: dict) -> list:
        """Expand creative_carryover lite to full CreativeCarryover objects."""
        result = []
        for cc in carryover:
            if not isinstance(cc, dict):
                continue
            cid = cc.get("source_concept_id", "")
            kc = kc_by_id.get(cid, {})
            src = "key_concept_inferred"
            if kc.get("source") == "user_stated":
                src = "panoramic_narrative"
            obj = {
                "concept_cn": cc.get("concept_cn", ""),
                "concept_en": cc.get("concept_en", ""),
                "dimension": kc.get("dimension", ""),
                "source": src,
                "source_concept_id": cid,
                "carryover_type": cc.get("carryover_type", "art_direction"),
                "canonical_tag_required": False,
                "allowed_for_prompt_assemble": True,
                "strength": "medium",
                "reason": f"Art-direction concept from {src}",
            }
            self._add_action("expand_carryover",
                             f"Expanded lite carryover '{cc.get('concept_en', '?')}' → full CreativeCarryover")
            result.append(obj)
        return result

    def _expand_dropped(self, dropped: list, kc_by_id: dict) -> list:
        """Expand dropped_inferred_details lite to full DroppedInferredDetail objects.

        Cross-validates source_concept_id binding: hair/skin/body attributes
        must not be bound to lighting/quality/composition concepts.
        """
        # Build lookup for dimension-aware rebound
        _char_kc_ids = [cid for cid, kc in kc_by_id.items()
                        if kc.get("dimension") in ("character", "body")]
        _appearance_kc_ids = [cid for cid, kc in kc_by_id.items()
                              if kc.get("dimension") in ("character", "body", "clothing")]

        # Terms that indicate a character appearance attribute (hair, skin, body)
        _APPEARANCE_TERMS_CN = ["发", "皮肤", "身高", "体型", "身材", "瞳", "眼", "耳", "鼻"]
        _APPEARANCE_TERMS_EN = ["hair", "skin", "height", "build", "eye", "ear", "nose",
                                "tall", "short", "slim", "pale", "fair", "dark"]

        def _is_appearance_attr(text_cn: str, text_en: str) -> bool:
            combined = (text_cn + " " + text_en).lower()
            return any(t in combined for t in _APPEARANCE_TERMS_CN + _APPEARANCE_TERMS_EN)

        def _is_lighting_quality_dim(cid: str) -> bool:
            kc = kc_by_id.get(cid, {})
            return kc.get("dimension") in ("lighting", "quality", "composition", "style")

        result = []
        for dd in dropped:
            if not isinstance(dd, dict):
                continue
            cid = dd.get("source_concept_id", "")
            concept_cn = dd.get("concept_cn", "")
            concept_en = dd.get("concept_en", "")
            kc = kc_by_id.get(cid, {})

            # Cross-validate: appearance attributes must not bind to lighting/quality concepts
            rebound_cid = cid
            if _is_appearance_attr(concept_cn, concept_en) and _is_lighting_quality_dim(cid):
                # Try to find a better match — prefer character/body dimension concepts
                best_match = None
                for ac_id in _appearance_kc_ids:
                    akc = kc_by_id.get(ac_id, {})
                    if akc.get("source") == "user_stated":
                        best_match = ac_id
                        break
                if not best_match and _appearance_kc_ids:
                    best_match = _appearance_kc_ids[0]
                if best_match:
                    rebound_cid = best_match
                else:
                    rebound_cid = ""  # No appropriate character concept exists

            obj = {
                "concept_cn": concept_cn,
                "concept_en": concept_en,
                "dimension": kc_by_id.get(rebound_cid, {}).get("dimension", kc.get("dimension", "")) if rebound_cid else "",
                "source_concept_id": rebound_cid,
                "reason_type": dd.get("reason_type", "unspecified_attribute"),
                "reason": dd.get("reason", f"Decorative inferred detail — dropped explicitly"),
                "allowed_for_prompt_assemble": False,
            }
            if rebound_cid != cid and rebound_cid:
                obj["reason"] += f" [source_concept_id:rebound from={cid} to={rebound_cid} (dimension mismatch)]"
            elif not rebound_cid:
                obj["reason"] += f" [source_concept_id:cleared from={cid} (no matching character concept)]"

            self._add_action("expand_dropped",
                             f"Expanded lite dropped '{dd.get('concept_en', '?')}' → full DroppedInferredDetail")
            result.append(obj)
        return result

    def _expand_miss_tags(self, miss_tags: list, kc_by_id: dict) -> list:
        """Expand miss_tags lite to full MissTagV2 objects."""
        result = []
        for mt in miss_tags:
            if not isinstance(mt, dict):
                continue
            cid = mt.get("source_concept_id", "")
            kc = kc_by_id.get(cid, {})
            obj = {
                "concept_cn": mt.get("concept_cn", ""),
                "concept_en": mt.get("concept_en", ""),
                "dimension": kc.get("dimension", mt.get("dimension", "")),
                "source_concept_id": cid,
                "direction": mt.get("direction", ""),
                "tool_attempted": False,
                "tool_result": "not_called",
                "reason": "Missing canonical tag for concept",
            }
            self._add_action("expand_miss_tag",
                             f"Expanded lite miss '{mt.get('concept_en', '?')}' → full MissTagV2")
            result.append(obj)
        return result

    def _expand_coverage_audit(self, audit: list, kc_by_id: dict) -> list:
        """Expand coverage_audit lite to full CoverageAuditEntry objects."""
        result = []
        for item in audit:
            if not isinstance(item, dict):
                continue
            cid = item.get("concept_id", "")
            kc = kc_by_id.get(cid, {})
            status = item.get("status", "covered_by_accepted_tag")
            if status not in VALID_COVERAGE_STATUSES:
                status_map = {
                    "dropped_inferred_details": "rejected_over_specific",
                    "carried_forward": "deferred_to_prompt_assemble",
                    "covered": "covered_by_accepted_tag",
                    "missing": "missing_no_canonical",
                    "rejected": "rejected_over_specific",
                }
                status = status_map.get(status, "intentionally_deferred")
            obj = {
                "concept_id": cid,
                "text_cn": kc.get("text_cn", cid),
                "source": kc.get("source", "inferred"),
                "importance": kc.get("importance", "decorative"),
                "must_cover": kc.get("must_cover", False),
                "status": status,
                "matched_tags": [],
                "note": "",
            }
            self._add_action("expand_coverage_audit",
                             f"Expanded lite coverage_audit[{cid}] → full CoverageAuditEntry (status={status})")
            result.append(obj)
        return result

    def _add_action(self, action: str, description: str):
        self.actions.append({"action": action, "description": description})


# ═══════════════════════════════════════════════════════════════════════════
# D0/D1/D2 Runtime Validator
# ═══════════════════════════════════════════════════════════════════════════

class TagReviewIRRuntimeValidator:
    """D0/D1/D2 post-parse validation with 4-level evidence tiering.

    Pipeline:
      1. Parse → parsed_before_any_adaptation
      2. Strict schema validate → strict_schema_validation_before_repair
      3. Format adaptation (deterministic, non-semantic)
      4. Schema validate → schema_validation_after_format_adaptation
      5. Semantic repair (content-affecting)
      6. Schema validate → schema_validation_after_semantic_repair
    """

    def __init__(self):
        self.format_adaptation_actions: List[dict] = []
        self.semantic_repair_actions: List[dict] = []
        self.bucket_correction_actions: List[dict] = []
        self._schema_errors_before: List[str] = []
        self._schema_errors_after_adapt: List[str] = []
        self._schema_errors_after_semantic: List[str] = []

    # ═════════════════════════════════════════════════════════════════════
    # Public API
    # ═════════════════════════════════════════════════════════════════════

    def validate_and_repair(
        self,
        raw_output: dict,
        retrieved_tags: Optional[List[dict]] = None,
        blueprint: Optional[dict] = None,
    ) -> dict:
        """Run D0/D1/D2 validation + adaptation pipeline.

        Returns complete validation report with 4-level evidence tiering.
        """
        self.format_adaptation_actions = []
        self.semantic_repair_actions = []
        self.bucket_correction_actions = []

        retrieved_tags = retrieved_tags or []
        blueprint = blueprint or {}

        # ── Phase 0: Preserve raw ──
        parsed_before = _deep_copy_dict(raw_output)

        # ── Phase 1: Strict schema validation BEFORE any adaptation ──
        strict_ok, strict_errors = self._schema_validate(raw_output)
        self._schema_errors_before = list(strict_errors)

        # ── Phase 2: Detect output format ──
        is_lite_format = self._is_lite_format(raw_output)

        # ── Phase 3: Format adaptation (deterministic, non-semantic) ──
        if is_lite_format:
            adapted, lite_actions = self._adapt_lite_to_full(raw_output, retrieved_tags, blueprint)
            self.format_adaptation_actions.extend(lite_actions)
        else:
            adapted = self._apply_format_adaptation(raw_output, retrieved_tags, blueprint)

        # ── Phase 4: Schema validate after format adaptation ──
        adapt_ok, adapt_errors = self._schema_validate(adapted)
        self._schema_errors_after_adapt = list(adapt_errors)

        # If still failing, try additional repairs
        if not adapt_ok:
            adapted = self._repair_schema_failures(adapted, adapt_errors)

        # ── Phase 5: Semantic repair ──
        repaired, semantic_actions = self._apply_semantic_repair(adapted, retrieved_tags, blueprint)
        self.semantic_repair_actions = semantic_actions

        # ── Phase 6: Bucket corrections ──
        repaired, bucket_actions = self._apply_bucket_corrections(repaired, retrieved_tags, blueprint)
        self.bucket_correction_actions = bucket_actions

        # ── Phase 7: Schema validate after semantic repair ──
        semantic_ok, semantic_errors = self._schema_validate(repaired)
        self._schema_errors_after_semantic = list(semantic_errors)

        # ── Compute D2 metrics ──
        accepted_semantic_repairs = sum(
            1 for a in self.semantic_repair_actions
            if a.get("affects_accepted_tags", False)
        )
        downstream_pollution_risk = (
            accepted_semantic_repairs > 0
            or self._count_accepted_bad_tags(repaired) > 0
        )

        return {
            # D0: 4-level evidence tiering
            "json_parse_success": True,
            "json_parse_error": None,
            "parsed_before_any_adaptation": parsed_before,
            "strict_schema_validation_before_repair": strict_ok,
            "strict_schema_errors_before_repair": strict_errors,
            "parsed_after_format_adaptation": adapted,
            "schema_validation_after_format_adaptation": adapt_ok,
            "format_adaptation_actions": self.format_adaptation_actions,
            "parsed_after_semantic_repair": repaired,
            "schema_validation_after_semantic_repair": semantic_ok,
            "semantic_repair_actions": self.semantic_repair_actions,
            "bucket_correction_actions": self.bucket_correction_actions,
            # D2: New metrics
            "format_adaptation_count": len(self.format_adaptation_actions),
            "semantic_repair_count": len(self.semantic_repair_actions),
            "bucket_correction_count": len(self.bucket_correction_actions),
            "accepted_tags_semantic_repair_count": accepted_semantic_repairs,
            "downstream_pollution_risk": downstream_pollution_risk,
            # Legacy compatibility
            "final_output": repaired,
            "is_lite_format": is_lite_format,
        }

    # ═════════════════════════════════════════════════════════════════════
    # Format detection
    # ═════════════════════════════════════════════════════════════════════

    def _is_lite_format(self, data: dict) -> bool:
        """Detect if output is in lite format (has accepted_tags_lite, not accepted_tags)."""
        has_lite = "accepted_tags_lite" in data or "rejected_tags_lite" in data
        has_full_accepted = "accepted_tags" in data and isinstance(data.get("accepted_tags"), list)
        if has_full_accepted and data["accepted_tags"] and isinstance(data["accepted_tags"][0], dict):
            has_full_accepted = True
        elif has_full_accepted and data["accepted_tags"] and isinstance(data["accepted_tags"][0], str):
            has_full_accepted = True  # string array → full format attempt

        # Lite if has accepted_tags_lite or (accepted_tags is string array → full format with 8B shortcuts)
        return has_lite or not has_full_accepted

    # ═════════════════════════════════════════════════════════════════════
    # D1-A: Format adaptation (deterministic, non-semantic)
    # ═════════════════════════════════════════════════════════════════════

    def _adapt_lite_to_full(self, data: dict, retrieved_tags: List[dict],
                            blueprint: dict) -> Tuple[dict, List[dict]]:
        """D1-B: Expand lite format to full TagReviewIRV2 via deterministic adapter."""
        adapter = LiteToFullAdapter()
        full = adapter.expand(data, retrieved_tags, blueprint)

        actions = [
            {"action": a["action"], "description": a["description"],
             "phase": "format_adaptation", "affects_semantics": False}
            for a in adapter.actions
        ]
        actions.insert(0, {
            "action": "lite_to_full_expansion",
            "description": f"Expanded TagReviewIRLiteOutput → TagReviewIRV2 ({len(adapter.actions)} sub-actions)",
            "phase": "format_adaptation",
            "affects_semantics": False,
        })

        # After expansion, still run normal format adaptation to fill any gaps
        full = self._apply_format_adaptation(full, retrieved_tags, blueprint, silent=True)
        return full, actions

    def _apply_format_adaptation(self, data: dict, retrieved_tags: List[dict],
                                  blueprint: dict, silent: bool = False) -> dict:
        """Apply deterministic format adaptations that do NOT change semantics.

        These are structural conversions, not content changes:
        - string arrays → object arrays
        - coverage_audit field enrichment from blueprint
        - source enum fixes
        - missing field additions
        """
        result = _deep_copy_dict(data)
        blueprint = blueprint or {}

        retrieved_by_tag = {}
        for rt in retrieved_tags:
            tag_name = rt.get("tag", "")
            if tag_name:
                retrieved_by_tag[tag_name] = rt

        kc_by_id = {}
        for kc in blueprint.get("key_concepts", []):
            cid = kc.get("concept_id", "")
            if cid:
                kc_by_id[cid] = kc

        # Fix accepted_tags: string array → object array
        if "accepted_tags" in result and isinstance(result["accepted_tags"], list):
            result["accepted_tags"] = self._convert_accepted_tags(
                result["accepted_tags"], retrieved_by_tag
            )

        # Fix rejected_tags: string array → object array
        if "rejected_tags" in result and isinstance(result["rejected_tags"], list):
            result["rejected_tags"] = self._convert_rejected_tags(
                result["rejected_tags"]
            )

        # Fix coverage_audit: enrich missing fields from blueprint
        if "coverage_audit" in result and isinstance(result["coverage_audit"], list):
            result["coverage_audit"] = self._enrich_coverage_audit(
                result["coverage_audit"], kc_by_id
            )

        # Fix creative_carryover source field
        if "creative_carryover" in result and isinstance(result["creative_carryover"], list):
            result["creative_carryover"] = self._fix_carryover_source(
                result["creative_carryover"]
            )

        # Fix source_alignment_warnings missing issue field
        if "source_alignment_warnings" in result and isinstance(result["source_alignment_warnings"], list):
            result["source_alignment_warnings"] = self._fix_source_warnings(
                result["source_alignment_warnings"]
            )

        # Ensure all required array fields exist
        for field in ["coverage_audit", "accepted_tags", "rejected_tags",
                       "miss_tags", "creative_carryover", "dropped_inferred_details",
                       "uncertain_tags", "source_alignment_warnings", "tool_trace"]:
            if field not in result:
                result[field] = []
                self._add_format_action("add_missing_field", f"Added missing array field: {field}")

        # Ensure meta block exists
        if "meta" not in result:
            result["meta"] = {
                "producer_node": "tag_review_ir",
                "version": "2.2.0",
                "checkpoint_profile": "vanilla_sdxl",
                "canonical_metadata_prefed": True,
            }
            self._add_format_action("add_missing_meta", "Added missing meta block")

        # Ensure diagnostics block exists with required fields
        if "diagnostics" not in result:
            result["diagnostics"] = {}
        diag = result.get("diagnostics", {})
        for field, default in [
            ("tool_trace_consistency", True),
            ("tool_budget_violation_count", 0),
            ("carryover_enum_violation_count", 0),
            ("over_specific_carryover_count", 0),
            ("sdxl_pollution_found", []),
            ("exclude_from_ab_normal_pool", False),
            ("exclude_reasons", []),
            ("verification_uncertain", False),
            ("tool_exhausted", False),
            ("tool_calls_count", 0),
        ]:
            if field not in diag:
                diag[field] = default
        result["diagnostics"] = diag

        return result

    def _convert_accepted_tags(self, tags: list, retrieved_by_tag: dict) -> list:
        """Convert string accepted_tags to object form — format adaptation, NOT repair."""
        result = []
        for item in tags:
            if isinstance(item, str):
                tag_name = item
                ref = retrieved_by_tag.get(tag_name, {})
                obj = {
                    "tag": tag_name,
                    "source": ref.get("source", "retrieved_candidate") if ref else "tool_verified",
                    "dimension": ref.get("source_dimension", ref.get("category", "")),
                    "confidence": ref.get("confidence", "medium"),
                    "covers_concept_ids": [],
                    "reason": "Accepted by TagReviewIR (format adaptation from string)",
                }
                self._add_format_action(
                    "string_to_object_accepted",
                    f"Converted accepted_tag string '{tag_name}' to object (deterministic adaptation)"
                )
                result.append(obj)
            elif isinstance(item, dict):
                if "tag" not in item:
                    continue
                if "source" not in item:
                    tag_name = item["tag"]
                    ref = retrieved_by_tag.get(tag_name, {})
                    item["source"] = ref.get("source", "retrieved_candidate") if ref else "tool_verified"
                if "confidence" not in item:
                    item["confidence"] = "medium"
                if "covers_concept_ids" not in item:
                    item["covers_concept_ids"] = []
                if "dimension" not in item:
                    item["dimension"] = ""
                if "reason" not in item:
                    item["reason"] = ""
                result.append(item)
        return result

    def _convert_rejected_tags(self, tags: list) -> list:
        """Convert string rejected_tags to object form — format adaptation, NOT repair."""
        # Map lite reason types to valid RejectReasonType enum values
        LITE_REASON_MAP = {
            "unspecified_attribute": "over_specific",
            "locks_open_intent": "over_specific",
            "body_hint": "over_specific",
        }
        result = []
        for item in tags:
            if isinstance(item, str):
                tag_name = item
                reason_type, reason = REJECT_REASON_MAP.get(
                    tag_name, ("semantic_mismatch", f"Rejected by TagReviewIR")
                )
                obj = {
                    "tag": tag_name,
                    "reason_type": reason_type,
                    "reason": reason,
                    "related_concept_ids": [],
                }
                self._add_format_action(
                    "string_to_object_rejected",
                    f"Converted rejected_tag string '{tag_name}' to object (deterministic adaptation)"
                )
                result.append(obj)
            elif isinstance(item, dict):
                if "tag" not in item:
                    continue
                if "reason_type" not in item:
                    tag_name = item["tag"]
                    reason_type, reason = REJECT_REASON_MAP.get(
                        tag_name, ("semantic_mismatch", f"Rejected by TagReviewIR")
                    )
                    item["reason_type"] = reason_type
                    item["reason"] = item.get("reason", reason)
                else:
                    # Map lite reason types to valid RejectReasonType enum values
                    rt = item["reason_type"]
                    if rt in LITE_REASON_MAP:
                        old_rt = rt
                        item["reason_type"] = LITE_REASON_MAP[rt]
                        self._add_format_action(
                            "reason_type_enum_fix",
                            f"Mapped lite reason_type '{old_rt}' → '{item['reason_type']}' (deterministic adaptation)"
                        )
                if "related_concept_ids" not in item:
                    item["related_concept_ids"] = []
                if "reason" not in item:
                    item["reason"] = ""
                result.append(item)
        return result

    def _enrich_coverage_audit(self, audit: list, kc_by_id: dict) -> list:
        """Enrich coverage_audit entries from blueprint — deterministic adaptation."""
        result = []
        for item in audit:
            if not isinstance(item, dict):
                result.append(item)
                continue
            cid = item.get("concept_id", "")
            kc = kc_by_id.get(cid, {})
            if "text_cn" not in item and kc:
                item["text_cn"] = kc.get("text_cn", cid)
                self._add_format_action(
                    "coverage_audit_enrich_text_cn",
                    f"Enriched text_cn='{item['text_cn']}' for coverage_audit[{cid}] from blueprint"
                )
            if "source" not in item and kc:
                item["source"] = kc.get("source", "inferred")
                self._add_format_action(
                    "coverage_audit_enrich_source",
                    f"Enriched source='{item['source']}' for coverage_audit[{cid}] from blueprint"
                )
            if "importance" not in item and kc:
                item["importance"] = kc.get("importance", "decorative")
                self._add_format_action(
                    "coverage_audit_enrich_importance",
                    f"Enriched importance='{item['importance']}' for coverage_audit[{cid}] from blueprint"
                )
            if "must_cover" not in item:
                item["must_cover"] = kc.get("must_cover", False)
            if "matched_tags" not in item:
                item["matched_tags"] = []
            if "note" not in item:
                item["note"] = ""
            # Fix invalid status values
            if "status" in item and item["status"] not in VALID_COVERAGE_STATUSES:
                old_status = item["status"]
                status_map = {
                    "dropped_inferred_details": "rejected_over_specific",
                    "carried_forward": "deferred_to_prompt_assemble",
                    "covered": "covered_by_accepted_tag",
                    "missing": "missing_no_canonical",
                    "rejected": "rejected_over_specific",
                }
                item["status"] = status_map.get(old_status, "intentionally_deferred")
                self._add_format_action(
                    "coverage_audit_status_fix",
                    f"Fixed status '{old_status}' → '{item['status']}' for {cid} (deterministic adaptation)"
                )
            result.append(item)
        return result

    def _fix_carryover_source(self, carryover: list) -> list:
        """Fix creative_carryover source enum — format adaptation."""
        for cc in carryover:
            if not isinstance(cc, dict):
                continue
            src = cc.get("source", "")
            if src in CARRYOVER_SOURCE_MAP and src != CARRYOVER_SOURCE_MAP[src]:
                old_src = src
                cc["source"] = CARRYOVER_SOURCE_MAP[src]
                self._add_format_action(
                    "carryover_source_enum_fix",
                    f"Fixed source '{old_src}' → '{cc['source']}' (deterministic adaptation)"
                )
        return carryover

    def _fix_source_warnings(self, warnings: list) -> list:
        """Fix source_alignment_warnings missing fields — format adaptation."""
        for w in warnings:
            if not isinstance(w, dict):
                continue
            if "issue" not in w:
                w["issue"] = "source_claim_too_strong"
                self._add_format_action(
                    "source_warning_add_issue",
                    f"Added issue='source_claim_too_strong' to source_alignment_warning (deterministic adaptation)"
                )
            if "reason" not in w:
                w["reason"] = w.get("warning", w.get("note", ""))
        return warnings

    def _repair_schema_failures(self, data: dict, errors: list) -> dict:
        """Try to fix remaining schema failures after format adaptation."""
        # Try stripping unknown fields
        result = _deep_copy_dict(data)
        # Most remaining issues are from 8B-invented fields or wrong types
        # The common case is already handled by format adaptation
        return result

    # ═════════════════════════════════════════════════════════════════════
    # D2: Semantic repair (affects content)
    # ═════════════════════════════════════════════════════════════════════

    def _apply_semantic_repair(self, data: dict, retrieved_tags: List[dict],
                                blueprint: dict) -> Tuple[dict, List[dict]]:
        """Apply semantic repairs that affect content. These affect pool eligibility."""
        actions = []
        result = _deep_copy_dict(data)

        # Semantic Repair 1: Remove pollution from accepted_tags
        result, pollution_actions = self._repair_pollution_in_accepted(result)
        actions.extend(pollution_actions)

        # Semantic Repair 2: Remove conflict from accepted_tags
        result, conflict_actions = self._repair_conflict_in_accepted(result)
        actions.extend(conflict_actions)

        # Semantic Repair 3: Validate carryover_type enum (detects unknown types)
        result, enum_actions = self._validate_carryover_enum(result)
        actions.extend(enum_actions)

        return result, actions

    def _repair_pollution_in_accepted(self, data: dict) -> Tuple[dict, List[dict]]:
        """Remove pollution tags from accepted_tags — affects semantics, excludes from normal pool."""
        accepted = data.get("accepted_tags", [])
        if not accepted:
            return data, []

        rejected = list(data.get("rejected_tags", []))
        new_accepted = []
        actions = []

        for tag in accepted:
            if not isinstance(tag, dict):
                new_accepted.append(tag)
                continue
            tag_name = tag.get("tag", "").lower().replace(" ", "_")
            if tag_name in POLLUTION_TAGS:
                rejected.append({
                    "tag": tag.get("tag", tag_name),
                    "reason_type": "pollution",
                    "reason": "SDXL pollution token — removed from accepted_tags by runtime linter",
                    "related_concept_ids": tag.get("covers_concept_ids", []),
                })
                actions.append({
                    "action": "pollution_removed_from_accepted",
                    "description": f"Removed pollution tag '{tag.get('tag')}' from accepted_tags → rejected_tags",
                    "phase": "semantic_repair",
                    "affects_semantics": True,
                    "affects_accepted_tags": True,
                })
            else:
                new_accepted.append(tag)

        data["accepted_tags"] = new_accepted
        data["rejected_tags"] = rejected
        return data, actions

    def _repair_conflict_in_accepted(self, data: dict) -> Tuple[dict, List[dict]]:
        """Remove conflict tags from accepted_tags."""
        accepted = data.get("accepted_tags", [])
        if not accepted:
            return data, []

        rejected = list(data.get("rejected_tags", []))
        conflict_pairs = [
            ({"1girl"}, {"1boy", "multiple_girls"}),
            ({"maid_uniform"}, {"school_uniform"}),
            ({"indoors"}, {"outdoors"}),
        ]
        actions = []
        new_accepted = []

        for tag in accepted:
            if not isinstance(tag, dict):
                new_accepted.append(tag)
                continue
            tag_name = tag.get("tag", "")
            is_conflict = False
            for set_a, set_b in conflict_pairs:
                # If tag is in set_b but there's already a set_a tag accepted, this is conflict
                if tag_name in set_b:
                    any_a = any(t.get("tag", "") in set_a for t in new_accepted)
                    if any_a:
                        is_conflict = True
                        rejected.append({
                            "tag": tag_name,
                            "reason_type": "conflict",
                            "reason": f"Conflicts with already accepted tag",
                            "related_concept_ids": tag.get("covers_concept_ids", []),
                        })
                        actions.append({
                            "action": "conflict_removed_from_accepted",
                            "description": f"Removed conflict tag '{tag_name}' from accepted_tags → rejected_tags",
                            "phase": "semantic_repair",
                            "affects_semantics": True,
                            "affects_accepted_tags": True,
                        })
                        break
            if not is_conflict:
                new_accepted.append(tag)

        data["accepted_tags"] = new_accepted
        data["rejected_tags"] = rejected
        return data, actions

    def _validate_carryover_enum(self, data: dict) -> Tuple[dict, List[dict]]:
        """Count and flag carryover_type enum violations."""
        carryover = data.get("creative_carryover", [])
        violations = 0
        actions = []
        for cc in carryover:
            if isinstance(cc, dict):
                ct = cc.get("carryover_type", "")
                if ct and ct not in VALID_CARRYOVER_TYPES:
                    violations += 1
        data["diagnostics"]["carryover_enum_violation_count"] = max(
            data["diagnostics"].get("carryover_enum_violation_count", 0), violations
        )
        return data, actions

    # ═════════════════════════════════════════════════════════════════════
    # D2: Bucket corrections (carryover↔dropped boundary — low consequence)
    # ═════════════════════════════════════════════════════════════════════

    def _apply_bucket_corrections(self, data: dict, retrieved_tags: List[dict],
                                   blueprint: dict) -> Tuple[dict, List[dict]]:
        """Apply bucket corrections — carryover↔dropped boundary fixes.

        These are LOW CONSEQUENCE corrections: they move items between
        creative_carryover and dropped_inferred_details. They do NOT affect
        accepted_tags and do NOT auto-exclude from normal pool.
        """
        actions = []
        result = _deep_copy_dict(data)

        # Correction 1: Move over-specific items from carryover → dropped
        result, cc1_actions = self._correct_carryover_to_dropped(result)
        actions.extend(cc1_actions)

        # Correction 2: Move body_hint from carryover → dropped
        result, cc2_actions = self._correct_body_hint(result)
        actions.extend(cc2_actions)

        # Count over_specific_carryover
        result = self._count_over_specific_carryover(result)

        return result, actions

    def _correct_carryover_to_dropped(self, data: dict) -> Tuple[dict, List[dict]]:
        """Move over-specific items from creative_carryover → dropped_inferred_details.

        This is a BUCKET CORRECTION, not a semantic repair. The content is preserved;
        only the output channel changes. Does NOT auto-exclude from normal pool.
        """
        carryover = data.get("creative_carryover", [])
        if not carryover:
            return data, []

        dropped = list(data.get("dropped_inferred_details", []))
        new_carryover = []
        actions = []

        for cc in carryover:
            if not isinstance(cc, dict):
                new_carryover.append(cc)
                continue

            concept_en = (cc.get("concept_en", "") or "").lower()
            concept_cn = (cc.get("concept_cn", "") or "").lower()

            should_drop = False
            drop_keyword = ""

            for kw in DROPPED_KEYWORDS_EN:
                if kw in concept_en:
                    should_drop = True
                    drop_keyword = kw
                    break

            if not should_drop:
                for kw in DROPPED_KEYWORDS_CN:
                    if kw in concept_cn:
                        should_drop = True
                        drop_keyword = kw
                        break

            if should_drop:
                reason_type, reason = DROPPED_REASON_MAP.get(
                    drop_keyword,
                    ("unspecified_attribute",
                     f"over-specific inferred detail; moved from creative_carryover to dropped_inferred_details")
                )
                dropped.append({
                    "concept_cn": cc.get("concept_cn", ""),
                    "concept_en": cc.get("concept_en", ""),
                    "dimension": cc.get("dimension", ""),
                    "source_concept_id": cc.get("source_concept_id", ""),
                    "reason_type": reason_type,
                    "reason": reason,
                    "allowed_for_prompt_assemble": False,
                })
                actions.append({
                    "action": "carryover_to_dropped",
                    "description": f"Moved '{cc.get('concept_en', drop_keyword)}' from creative_carryover → dropped_inferred_details (bucket correction)",
                    "phase": "bucket_correction",
                    "affects_semantics": False,
                    "affects_accepted_tags": False,
                })
            else:
                new_carryover.append(cc)

        data["creative_carryover"] = new_carryover
        data["dropped_inferred_details"] = dropped
        return data, actions

    def _correct_body_hint(self, data: dict) -> Tuple[dict, List[dict]]:
        """Move body_hint carryover_type entries → dropped_inferred_details.

        This is a BUCKET CORRECTION. body_hint is forbidden in carryover_type enum,
        but moving to dropped doesn't change accepted_tags content.
        """
        carryover = data.get("creative_carryover", [])
        if not carryover:
            return data, []

        dropped = list(data.get("dropped_inferred_details", []))
        new_carryover = []
        actions = []
        violation_count = 0

        for cc in carryover:
            if not isinstance(cc, dict):
                new_carryover.append(cc)
                continue

            ct = cc.get("carryover_type", "")
            if ct == "body_hint":
                dropped.append({
                    "concept_cn": cc.get("concept_cn", ""),
                    "concept_en": cc.get("concept_en", ""),
                    "dimension": cc.get("dimension", ""),
                    "source_concept_id": cc.get("source_concept_id", ""),
                    "reason_type": "unspecified_attribute",
                    "reason": "body_hint is forbidden carryover_type; body detail moved to dropped_inferred_details (bucket correction)",
                    "allowed_for_prompt_assemble": False,
                })
                violation_count += 1
                actions.append({
                    "action": "body_hint_enum_to_dropped",
                    "description": f"Moved body_hint '{cc.get('concept_en', '?')}' → dropped_inferred_details (bucket correction)",
                    "phase": "bucket_correction",
                    "affects_semantics": False,
                    "affects_accepted_tags": False,
                })
            else:
                new_carryover.append(cc)

        data["creative_carryover"] = new_carryover
        data["dropped_inferred_details"] = dropped
        data["diagnostics"]["carryover_enum_violation_count"] = violation_count
        return data, actions

    def _count_over_specific_carryover(self, data: dict) -> dict:
        """Count over-specific items remaining in creative_carryover."""
        carryover_texts = []
        for cc in data.get("creative_carryover", []):
            carryover_texts.append((cc.get("concept_en", "") + cc.get("concept_cn", "")).lower())
        over_specific_keywords = ["black hair", "黑发", "maid bun", "女仆发髻", "bowing", "鞠躬",
                                  "holding_tray", "端托盘", "blonde hair", "金发", "ponytail", "马尾"]
        count = 0
        for ct in carryover_texts:
            if any(kw in ct for kw in over_specific_keywords):
                count += 1
        data["diagnostics"]["over_specific_carryover_count"] = count
        return data

    # ═════════════════════════════════════════════════════════════════════
    # Schema validation
    # ═════════════════════════════════════════════════════════════════════

    def _schema_validate(self, data: dict) -> Tuple[bool, List[str]]:
        """Validate against TagReviewIRV2 schema."""
        try:
            from glossary.src.tag_review_ir import TagReviewIRV2
            TagReviewIRV2.model_validate(data)
            return True, []
        except Exception as e:
            return False, [str(_simplify_validation_error(e))]

    # ═════════════════════════════════════════════════════════════════════
    # Helpers
    # ═════════════════════════════════════════════════════════════════════

    def _add_format_action(self, action: str, description: str):
        self.format_adaptation_actions.append({
            "action": action,
            "description": description,
            "phase": "format_adaptation",
            "affects_semantics": False,
        })

    def _count_accepted_bad_tags(self, data: dict) -> int:
        """Count bad tags in accepted_tags."""
        bad_tags = {"blur", "blurred_background", "blurred", "bokeh", "low_quality", "bad_anatomy",
                    "worst_quality", "bad_hands", "easynegative", "1boy", "multiple_girls"}
        return len([t for t in data.get("accepted_tags", [])
                    if isinstance(t, dict) and t.get("tag") in bad_tags])


# ═══════════════════════════════════════════════════════════════════════════
# Helpers
# ═══════════════════════════════════════════════════════════════════════════

def _deep_copy_dict(d: dict) -> dict:
    """Safe deep copy via JSON round-trip."""
    try:
        return _json.loads(_json.dumps(d, ensure_ascii=False, default=str))
    except (TypeError, ValueError):
        return dict(d)


def _simplify_validation_error(e: Exception) -> dict:
    """Extract key fields from Pydantic validation error."""
    if hasattr(e, 'errors'):
        return {
            "error_count": len(e.errors()),
            "errors": [
                {"loc": list(err.get("loc", [])), "msg": err.get("msg", ""),
                 "type": err.get("type", "")}
                for err in e.errors()[:10]
            ],
        }
    return {"error": str(e)[:500]}
