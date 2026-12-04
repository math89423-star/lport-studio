"""Identity Invariant Validator — enforces structural consistency in TagReviewIR.

Runs AFTER TagReviewIR and BEFORE PromptAssemble. Checks:
  1. No tag/concept appears in both accepted_tags and dropped_inferred_details.
  2. No tag/concept appears in both accepted_tags and rejected_tags.
  3. No tag appears in both creative_carryover and dropped_inferred_details
     (unless an explicit routed reason is provided).
  4. user_stated core hard_visual concepts are NOT in dropped_inferred_details.

On failure: validator_error=true → E2E fail → do not proceed to renderer.
"""

from __future__ import annotations

from typing import List, Dict, Optional, Any
import re


def _normalize(tag: str) -> str:
    """Normalize tag for comparison: pink hair ↔ pink_hair."""
    return tag.strip().lower().replace(" ", "_").replace("-", "_")


def validate_identity_invariant(
    tag_review: dict,
    blueprint: Optional[dict] = None,
) -> dict:
    """Validate TagReviewIR identity invariants.

    Args:
        tag_review: TagReviewIRV2 dict with accepted_tags, rejected_tags,
                    dropped_inferred_details, creative_carryover, miss_tags.
        blueprint: VisualBlueprintIR dict (optional, for concept-level checks).

    Returns:
        {"passed": bool, "conflicts": [...], "corrections": [...]}
    """
    conflicts: List[dict] = []
    corrections: List[dict] = []

    # Extract tag sets
    accepted_tags: List[dict] = tag_review.get("accepted_tags", []) or []
    rejected_tags: List[dict] = tag_review.get("rejected_tags", []) or []
    dropped_items: List[dict] = tag_review.get("dropped_inferred_details", []) or []
    carryover_items: List[dict] = tag_review.get("creative_carryover", []) or []

    accepted_en_set = {_normalize(t.get("tag_en", "")) for t in accepted_tags if t.get("tag_en")}
    rejected_en_set = {_normalize(t.get("tag_en", "")) for t in rejected_tags if t.get("tag_en")}
    dropped_en_set = {_normalize(d.get("tag", d.get("concept", d.get("text_cn", ""))))
                      for d in dropped_items}
    dropped_text_set = set()
    for d in dropped_items:
        for k in ("concept_cn", "text_cn", "concept", "text"):
            v = d.get(k, "")
            if v:
                dropped_text_set.add(v)
                break

    carryover_en_set = {_normalize(c.get("concept_cn", c.get("text", "")))
                        for c in carryover_items}

    # ═══ Rule 1: No tag in accepted AND dropped ═══
    for tag_en in accepted_en_set:
        if tag_en and tag_en in dropped_en_set:
            conflicts.append({
                "concept_id": "tag:" + tag_en,
                "conflict_type": "accepted_and_dropped",
                "accepted": [tag_en],
                "dropped": [tag_en],
                "severity": "error",
                "rule": "R1_accepted_dropped_conflict",
            })
        # Also check via text match
        if tag_en:
            for d_text in dropped_text_set:
                if _normalize(d_text) == tag_en:
                    conflicts.append({
                        "concept_id": "tag:" + tag_en,
                        "conflict_type": "accepted_and_dropped_text",
                        "accepted": [tag_en],
                        "dropped": [d_text],
                        "severity": "error",
                        "rule": "R1_text_match",
                    })

    # ═══ Rule 2: No tag in accepted AND rejected ═══
    for tag_en in accepted_en_set:
        if tag_en and tag_en in rejected_en_set:
            conflicts.append({
                "concept_id": "tag:" + tag_en,
                "conflict_type": "accepted_and_rejected",
                "accepted": [tag_en],
                "rejected": [tag_en],
                "severity": "error",
                "rule": "R2_accepted_rejected_conflict",
            })

    # ═══ Rule 3: No carryover in dropped (unless routed) ═══
    for c_text in carryover_en_set:
        if c_text and c_text in dropped_en_set:
            # Check if carryover has explicit routed reason
            routed = False
            for c in carryover_items:
                cc_text = _normalize(c.get("concept_cn", c.get("text", "")))
                if cc_text == c_text and c.get("routed_reason"):
                    routed = True
                    break
            if not routed:
                conflicts.append({
                    "concept_id": "carryover:" + c_text,
                    "conflict_type": "carryover_and_dropped",
                    "carryover": [c_text],
                    "dropped": [c_text],
                    "severity": "warning",
                    "rule": "R3_carryover_dropped_overlap",
                })

    # ═══ Rule 4: user_stated core hard_visual NOT in dropped ═══
    if blueprint:
        key_concepts = blueprint.get("key_concepts", []) or []
        for kc in key_concepts:
            if (kc.get("source") == "user_stated"
                    and kc.get("importance") == "core"
                    and kc.get("concept_layer", "hard_visual") == "hard_visual"
                    and kc.get("must_cover", False)):
                text_cn = kc.get("text_cn", "")
                concept_id = kc.get("concept_id", "")

                # Check if this concept appears in dropped_inferred_details
                for d in dropped_items:
                    d_cn = d.get("concept_cn", d.get("text_cn", d.get("concept", d.get("text", ""))))
                    if d_cn and (d_cn in text_cn or text_cn in d_cn):
                        # Move to corrections: route to carryover or miss_tags
                        corrections.append({
                            "concept_id": concept_id,
                            "text_cn": text_cn,
                            "action": "move_from_dropped",
                            "target": "creative_carryover",
                            "reason": f"user_stated core hard_visual must not be dropped",
                            "original_dropped_item": d,
                        })
                        conflicts.append({
                            "concept_id": concept_id,
                            "conflict_type": "user_stated_core_dropped",
                            "text_cn": text_cn,
                            "severity": "error",
                            "rule": "R4_user_stated_core_dropped",
                        })

    # Check for accepted/dropped conflict via concept_id matching
    accepted_concept_ids = set()
    for t in accepted_tags:
        cids = t.get("covers_concept_ids", []) or []
        accepted_concept_ids.update(cids)
    dropped_concept_ids = set()
    for d in dropped_items:
        cid = d.get("concept_id", d.get("source_concept_id", ""))
        if cid:
            dropped_concept_ids.add(cid)
    for cid in accepted_concept_ids:
        if cid and cid in dropped_concept_ids:
            conflicts.append({
                "concept_id": cid,
                "conflict_type": "accepted_and_dropped_cid",
                "severity": "error",
                "rule": "R1_concept_id_match",
            })

    return {
        "passed": len([c for c in conflicts if c.get("severity") == "error"]) == 0,
        "conflicts": conflicts,
        "corrections": corrections,
    }
