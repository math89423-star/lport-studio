"""
C2.5 — Plan Enrichment: resolved anchor data → AnimaAssemblyPlan.

Extracted from Node1 (anima_intent_assembler.py) to keep Node1 focused on
LLM assembly. Runs AFTER LLM response parsing — the LLM never sees
canonical tokens.

Matching strategy (C2.5 — anchor_id precise binding):
  1. PRIMARY: Match by raw_user_mention appearing in character_anchor.name
     (semantic match, stable under subject block reordering).
  2. FALLBACK: Position-based matching (nth anchor -> nth subject block).
     When fallback is used, the strategy is logged as "position_fallback".
  3. Multi-character: subject_blocks order change does NOT swap canonical_tag.
"""

from __future__ import annotations

import logging
from typing import Any, Dict, List, Optional, Set

from .schemas.anima_schemas import (
    AnimaAssemblyPlan,
    FidelityPin,
    FidelityTraceItem,
)

_logger = logging.getLogger(__name__)


# ── Public API ──────────────────────────────────────────────────────────────

def enrich_plan_with_resolved_data(
    plan: AnimaAssemblyPlan,
    resolved_anchors: Optional[List[Dict[str, Any]]],
    fidelity_pins: Optional[List[Dict[str, Any]]],
) -> None:
    """C2.5: Enrich assembly plan with resolved anchor data from Node R.

    This runs AFTER LLM response parsing — the LLM never sees canonical tokens.

    Matching strategy (C2.5 — anchor_id precise binding):
      1. PRIMARY: Match by raw_user_mention appearing in character_anchor.name
         (semantic match, stable under subject block reordering).
      2. FALLBACK: Position-based matching (nth anchor -> nth subject block).
         When fallback is used, the strategy is logged.
      3. Multi-character: subject_blocks order change does NOT swap canonical_tag.

    Populates:
      - CharacterAnchor extensions (canonical_tag, token_verified, etc.)
      - C2.5: anchor_id, namespace, token_format on CharacterAnchor
      - StyleStrategy.character_tags
      - AnimaAssemblyPlan.fidelity_pins + fidelity_trace

    Args:
        plan: The AnimaAssemblyPlan to enrich (mutated in place).
        resolved_anchors: Serialized ResolvedAssetAnchor dicts (or objects) from Node R.
        fidelity_pins: Serialized FidelityPin dicts from FidelityPinBuilder.
    """
    if not resolved_anchors:
        resolved_anchors = []

    # Collect character tags for StyleStrategy
    char_tags: List[str] = []

    # ── First-pass: name matching (primary strategy) ──
    matched_sb_indices: Set[int] = set()
    anchor_to_sb: Dict[int, int] = {}

    for i, anchor_data in enumerate(resolved_anchors):
        if not isinstance(anchor_data, dict):
            continue

        mention = _extract_field(anchor_data, "raw_user_mention", "")
        if not mention:
            continue

        best_sb_idx = None
        for j, sb in enumerate(plan.subject_blocks):
            if j in matched_sb_indices:
                continue
            ca_name = (sb.character_anchor.name or "").strip()
            if not ca_name:
                continue
            if mention in ca_name or ca_name in mention:
                best_sb_idx = j
                break

        if best_sb_idx is not None:
            anchor_to_sb[i] = best_sb_idx
            matched_sb_indices.add(best_sb_idx)

    # ── Second pass: position-based fallback for unmatched anchors ──
    for i, anchor_data in enumerate(resolved_anchors):
        if not isinstance(anchor_data, dict):
            continue

        if i in anchor_to_sb:
            sb_idx = anchor_to_sb[i]
            matching_strategy = "name_match"
        elif i < len(plan.subject_blocks) and i not in list(anchor_to_sb.values()):
            sb_idx = i
            matching_strategy = "position_fallback"
        else:
            unmatched = [j for j in range(len(plan.subject_blocks)) if j not in matched_sb_indices]
            if unmatched:
                sb_idx = unmatched[0]
                matched_sb_indices.add(sb_idx)
                matching_strategy = "position_fallback_residual"
            else:
                continue

        sb = plan.subject_blocks[sb_idx]
        ca = sb.character_anchor

        # ── Extract fields (handles both dict and object) ──
        mention = _extract_field(anchor_data, "raw_user_mention", "")
        token = _extract_field(anchor_data, "asset_token", "") or ""
        status = _extract_field(anchor_data, "resolution_status", "unresolved")
        verified = _extract_field(anchor_data, "token_verified", False)
        anchor_id = _extract_field(anchor_data, "anchor_id", "")
        ns = _extract_field(anchor_data, "namespace", "danbooru")
        tf = _extract_field(anchor_data, "token_format", "canonical_danbooru_tag")
        # C6.2B: Extract fallback fields
        fallback_mode = _extract_field(anchor_data, "fallback_mode", "none")
        fallback_text = _extract_field(anchor_data, "fallback_text", "") or ""
        fallback_render_marker = _extract_field(anchor_data, "fallback_render_marker", "") or ""

        profile = (
            anchor_data.get("profile", {}) if isinstance(anchor_data, dict)
            else getattr(anchor_data, "profile", None)
        )
        if isinstance(profile, dict):
            display_name = profile.get("display_name", "")
            series_tag = profile.get("series_tag", "")
        elif hasattr(profile, 'display_name'):
            display_name = profile.display_name or ""
            series_tag = profile.series_tag or ""
        else:
            display_name = ""
            series_tag = ""

        # ── Enrich CharacterAnchor ──
        if not ca.display_name:
            ca.display_name = display_name or ca.name
        if not ca.raw_user_mention:
            ca.raw_user_mention = mention
        if token:
            ca.canonical_tag = token
        ca.token_verified = bool(verified)
        ca.resolution_status = str(status) if status else "unresolved"
        # C2.5: anchor_id, namespace, token_format
        ca.anchor_id = str(anchor_id) if anchor_id else ""
        ca.namespace = str(ns) if ns else "danbooru"
        ca.token_format = str(tf) if tf else "canonical_danbooru_tag"
        # C6.2B: Enrich fallback fields
        ca.fallback_mode = str(fallback_mode) if fallback_mode else "none"
        ca.fallback_text = fallback_text
        ca.fallback_render_marker = fallback_render_marker
        # AR-28: Enrich franchise source tracking
        ca.franchise_source = _extract_field(anchor_data, "franchise_source", "") or ""

        if matching_strategy.startswith("position_fallback"):
            _logger.info(
                "[C2.5] position_fallback: anchor[%d] '%s' -> subject_block[%d] '%s'",
                i, mention, sb_idx, ca.name,
            )

        if token:
            char_tags.append(token)

    # Set character_tags on style_strategy
    plan.style_strategy.character_tags = char_tags

    # ── C5.2: Collect resolved artist canonical tags ──
    artist_tags: List[str] = list(plan.style_strategy.artist_tags)  # preserve existing
    for anchor_data in resolved_anchors:
        if not isinstance(anchor_data, dict):
            continue
        asset_type = _extract_field(anchor_data, "asset_type", "character")
        if asset_type != "artist":
            continue
        token = _extract_field(anchor_data, "asset_token", "") or ""
        token_verified = _extract_field(anchor_data, "token_verified", False)
        if token and token_verified:
            if token not in artist_tags:
                artist_tags.append(token)
    plan.style_strategy.artist_tags = artist_tags

    # Attach fidelity pins to plan
    if fidelity_pins:
        for pin_data in fidelity_pins:
            if not isinstance(pin_data, dict):
                continue
            plan.fidelity_pins.append(FidelityPin(
                asset_token=pin_data.get("asset_token", ""),
                raw_user_mention=pin_data.get("raw_user_mention", ""),
                display_name=pin_data.get("display_name", ""),
                series_tag=pin_data.get("series_tag", ""),
                resolution_status=pin_data.get("resolution_status", "unresolved"),
                evidence_level=pin_data.get("evidence_level", "E0_no_evidence"),
                token_verified=pin_data.get("token_verified", False),
                required=pin_data.get("required", False),
                typo_corrected=pin_data.get("typo_corrected", False),
                original_query=pin_data.get("original_query", ""),
                anchor_id=pin_data.get("anchor_id", ""),
                namespace=pin_data.get("namespace", "danbooru"),
                token_format=pin_data.get("token_format", "canonical_danbooru_tag"),
            ))
            plan.fidelity_trace.append(FidelityTraceItem(
                token=pin_data.get("asset_token", ""),
                stage="node1_plan",
                status="pin_created" if pin_data.get("required") else "skipped",
                detail="Enriched subject block with canonical tag",
            ))


# ── Helpers ─────────────────────────────────────────────────────────────────

def _extract_field(data: Any, key: str, default: Any = "") -> Any:
    """Extract a field from either a dict or an object with attribute access.

    C2.5: Supports both serialized dicts and native ResolvedAssetAnchor objects.
    Unwraps enum values to their string representation.
    """
    if isinstance(data, dict):
        return data.get(key, default)
    if hasattr(data, key):
        val = getattr(data, key, default)
        if hasattr(val, 'value'):
            return val.value
        return val
    return default
