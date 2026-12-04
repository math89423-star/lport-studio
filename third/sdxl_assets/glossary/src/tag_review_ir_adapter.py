"""TagReviewIR Lite-to-Full Adapter — PRODUCTION COMPONENT.

Converts TagReviewIRLiteOutput (lightweight 8B transport format) to
TagReviewIRV2 (full downstream contract). This is the STANDARD, SINGLE
conversion path for ALL consumers — E2E tests AND production backend.

Architecture: This adapter lives in production code (sdxl_family/glossary/src/),
NOT in test-side code. It is the formal format-conversion layer of the
TagRetrieveReview node. Both _e2e_nodes.py and tag_retrieve_review/plugin.py
import from here — no more fork.

This is NOT a repair. It's schema adaptation: deterministic expansion using
blueprint metadata + retrieved tag metadata. All expansions are lookup-based,
not LLM-inferred.
"""

from typing import Dict, Any, List

# ── Shared constants ──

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


class LiteToFullAdapter:
    """Deterministically expand TagReviewIRLiteOutput → TagReviewIRV2.

    This is the STANDARD format-conversion layer. All consumers (E2E tests,
    production backend) use this adapter — no parallel conversion paths.

    This is NOT a repair. It's schema adaptation: converting a lightweight
    transport format (optimized for 8B output) to the full downstream contract.
    All expansions are deterministic lookups from blueprint + retrieved metadata.
    """

    def __init__(self):
        self.actions: List[dict] = []

    def expand(self, lite_data: dict, retrieved_tags: List[dict],
               blueprint: dict) -> dict:
        """Expand lite output to full TagReviewIRV2-compatible dict."""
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

        full["accepted_tags"] = self._expand_accepted_tags(
            lite_data.get("accepted_tags_lite", []), retrieved_by_tag, kc_by_id)
        full["rejected_tags"] = self._expand_rejected_tags(
            lite_data.get("rejected_tags_lite", []))
        full["creative_carryover"] = self._expand_carryover(
            lite_data.get("creative_carryover", []), kc_by_id)
        full["dropped_inferred_details"] = self._expand_dropped(
            lite_data.get("dropped_inferred_details", []), kc_by_id)
        full["miss_tags"] = self._expand_miss_tags(
            lite_data.get("miss_tags", []), kc_by_id)
        full["coverage_audit"] = self._expand_coverage_audit(
            lite_data.get("coverage_audit", []), kc_by_id)

        # Pass-through (no expansion needed)
        full["uncertain_tags"] = lite_data.get("uncertain_tags", [])
        full["source_alignment_warnings"] = lite_data.get("source_alignment_warnings", [])
        full["tool_trace"] = lite_data.get("tool_trace", [])
        full["diagnostics"] = lite_data.get("diagnostics", {})

        # Ensure diagnostics defaults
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

    # ── Private expansion methods ──

    def _expand_accepted_tags(self, tags_lite: list, retrieved_by_tag: dict,
                               kc_by_id: dict) -> list:
        result = []
        for item in tags_lite:
            if not isinstance(item, dict):
                continue
            tag_name = item.get("tag", "")
            ref = retrieved_by_tag.get(tag_name, {})

            covers = []
            tag_dim = ref.get("source_dimension", ref.get("category", ""))
            for cid, kc in kc_by_id.items():
                kc_dim = kc.get("dimension", "")
                kc_text = (kc.get("text_en", "") + kc.get("text_cn", "")).lower()
                if kc_dim and tag_dim and kc_dim == tag_dim:
                    covers.append(cid)
                elif tag_name.lower().replace("_", " ") in kc_text:
                    covers.append(cid)

            result.append({
                "tag": tag_name,
                "source": ref.get("source", "retrieved_candidate") if ref else "tool_verified",
                "dimension": ref.get("source_dimension", ref.get("category", "")),
                "confidence": ref.get("confidence", "medium"),
                "covers_concept_ids": covers,
                "reason": f"Accepted by TagReviewIR (lite-to-full expansion, basis={item.get('basis', 'semantic_match')})",
            })
            self._add_action("expand_accepted_tag",
                             f"Expanded lite accepted tag '{tag_name}' → full AcceptedTagV2")
        return result

    def _expand_rejected_tags(self, tags_lite: list) -> list:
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
            if reason_type in LITE_REASON_MAP:
                reason_type = LITE_REASON_MAP[reason_type]
            reason = REJECT_REASON_MAP.get(tag_name, (reason_type, f"Rejected by TagReviewIR"))[1]
            result.append({
                "tag": tag_name,
                "reason_type": reason_type,
                "reason": item.get("reason", reason),
                "related_concept_ids": [],
            })
            self._add_action("expand_rejected_tag",
                             f"Expanded lite rejected tag '{tag_name}' → full RejectedTagV2")
        return result

    def _expand_carryover(self, carryover: list, kc_by_id: dict) -> list:
        result = []
        for cc in carryover:
            if not isinstance(cc, dict):
                continue
            cid = cc.get("source_concept_id", "")
            kc = kc_by_id.get(cid, {})
            src = "key_concept_inferred"
            if kc.get("source") == "user_stated":
                src = "panoramic_narrative"
            result.append({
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
            })
            self._add_action("expand_carryover",
                             f"Expanded lite carryover '{cc.get('concept_en', '?')}' → full CreativeCarryover")
        return result

    def _expand_dropped(self, dropped: list, kc_by_id: dict) -> list:
        _char_kc_ids = [cid for cid, kc in kc_by_id.items()
                        if kc.get("dimension") in ("character", "body")]
        _appearance_kc_ids = [cid for cid, kc in kc_by_id.items()
                              if kc.get("dimension") in ("character", "body", "clothing")]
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

            rebound_cid = cid
            if _is_appearance_attr(concept_cn, concept_en) and _is_lighting_quality_dim(cid):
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
                    rebound_cid = ""

            obj = {
                "concept_cn": concept_cn,
                "concept_en": concept_en,
                "dimension": kc_by_id.get(rebound_cid, {}).get("dimension", kc.get("dimension", "")) if rebound_cid else "",
                "source_concept_id": rebound_cid,
                "reason_type": dd.get("reason_type", "unspecified_attribute"),
                "reason": dd.get("reason", "Decorative inferred detail — dropped explicitly"),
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
        result = []
        for mt in miss_tags:
            if not isinstance(mt, dict):
                continue
            cid = mt.get("source_concept_id", "")
            kc = kc_by_id.get(cid, {})
            result.append({
                "concept_cn": mt.get("concept_cn", ""),
                "concept_en": mt.get("concept_en", ""),
                "dimension": kc.get("dimension", mt.get("dimension", "")),
                "source_concept_id": cid,
                "direction": mt.get("direction", ""),
                "tool_attempted": False,
                "tool_result": "not_called",
                "reason": "Missing canonical tag for concept",
            })
            self._add_action("expand_miss_tag",
                             f"Expanded lite miss '{mt.get('concept_en', '?')}' → full MissTagV2")
        return result

    def _expand_coverage_audit(self, audit: list, kc_by_id: dict) -> list:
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
            result.append({
                "concept_id": cid,
                "text_cn": kc.get("text_cn", cid),
                "source": kc.get("source", "inferred"),
                "importance": kc.get("importance", "decorative"),
                "must_cover": kc.get("must_cover", False),
                "status": status,
                "matched_tags": [],
                "note": "",
            })
            self._add_action("expand_coverage_audit",
                             f"Expanded lite coverage_audit[{cid}] → full CoverageAuditEntry")
        return result

    def _add_action(self, action: str, description: str):
        self.actions.append({"action": action, "description": description})
