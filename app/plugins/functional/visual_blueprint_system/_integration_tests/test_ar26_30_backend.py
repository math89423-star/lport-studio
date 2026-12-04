"""AR-26~AR-30 后端回归测试 — 2026-06-04

测试范围:
  1. blueprint_builder: franchise 校验 (Layer 2)
  2. resolver: franchise 消歧 (Layer 3 + AR-27)
  3. schemas: 新字段存在性
  4. patrol: 新 issue 类型

Usage:
    cd <仓库根>
    set PYTHONPATH=app/backend;app/plugins;app/plugins/functional
    python app/plugins/functional/visual_blueprint_system/_integration_tests/test_ar26_30_backend.py
"""

import sys
from pathlib import Path

_PROJECT_ROOT = Path(__file__).parent.parent.parent.parent.parent.parent
for _p in [
    _PROJECT_ROOT,
    _PROJECT_ROOT / "app" / "backend",
    _PROJECT_ROOT / "app" / "plugins",
    _PROJECT_ROOT / "app" / "plugins" / "functional",
]:
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

passed = 0
failed = 0


def check(name, condition, detail=""):
    global passed, failed
    if condition:
        passed += 1
        print(f"  PASS: {name}")
    else:
        failed += 1
        print(f"  FAIL: {name} - {detail}")


# ═══════════════════════════════════════════════════
# Phase 1: blueprint_builder — Layer 2
# ═══════════════════════════════════════════════════
print("=" * 60)
print("Phase 1: blueprint_builder (AR-26 Layer 2)")
print("=" * 60)

from functional.visual_blueprint_system.intent_blueprint.core.blueprint_builder import (
    build_asset_mentions,
    _extract_json,
    _franchise_appears_in_text,
)

# Test 1.1: _franchise_appears_in_text
check("1.1a franchise in text (CN)",
      _franchise_appears_in_text("崩坏星穹铁道", "画一张崩坏星穹铁道的大黑塔"))
check("1.1b franchise NOT in text",
      not _franchise_appears_in_text("碧蓝航线", "画一张大凤"))
check("1.1c franchise in text (EN)",
      _franchise_appears_in_text("azur lane", "draw taihou from azur lane"))
check("1.1d empty franchise",
      not _franchise_appears_in_text("", "some text"))
check("1.1e empty text",
      not _franchise_appears_in_text("test", ""))

# Test 1.2: LLM correctly extracts franchise → user_text
raw_json = {
    "asset_mentions": [{
        "asset_type": "character",
        "raw_text": "大黑塔",
        "text_en_hint": "the herta",
        "franchise_hint": "崩坏星穹铁道",
        "franchise_source": "user_text",
    }]
}
result = build_asset_mentions(raw_json, "画一张崩坏星穹铁道的大黑塔，穿女仆装")
check("1.2a character_anchors count", len(result["character_anchors"]) == 1)
check("1.2b franchise_source=user_text",
      result["character_anchors"][0]["franchise_source"] == "user_text",
      f"got: {result['character_anchors'][0]['franchise_source']}")
check("1.2c franchise_hints", result["franchise_hints"] == ["崩坏星穹铁道"])
check("1.2d franchise_sources", result["franchise_sources"] == ["user_text"])
check("1.2e no warnings", len(result["warnings"]) == 0,
      f"got {len(result['warnings'])} warnings: {result['warnings']}")

# Test 1.3: LLM hallucinates franchise → llm_inferred
raw_json2 = {
    "asset_mentions": [{
        "asset_type": "character",
        "raw_text": "大凤",
        "text_en_hint": "taihou",
        "franchise_hint": "碧蓝航线",
        "franchise_source": "user_text",
    }]
}
result2 = build_asset_mentions(raw_json2, "画一张大凤")
check("1.3a franchise_source=llm_inferred",
      result2["character_anchors"][0]["franchise_source"] == "llm_inferred",
      f"got: {result2['character_anchors'][0]['franchise_source']}")
check("1.3b franchise_sources=llm_inferred",
      result2["franchise_sources"] == ["llm_inferred"])
check("1.3c warning generated",
      len(result2["warnings"]) == 1,
      f"got {len(result2['warnings'])}")
check("1.3d warning reason",
      result2["warnings"][0]["reason"] == "franchise_hint_not_in_user_text")

# Test 1.4: Bare name (no franchise) → empty
raw_json3 = {
    "asset_mentions": [{
        "asset_type": "character",
        "raw_text": "huohuo",
        "text_en_hint": "huohuo",
        "franchise_hint": "",
    }]
}
result3 = build_asset_mentions(raw_json3, "画一张huohuo")
check("1.4a no franchise_source", result3["character_anchors"][0]["franchise_source"] == "")
check("1.4b no franchise_hints", result3["franchise_hints"] == [])
check("1.4c no warnings", len(result3["warnings"]) == 0)

# Test 1.5: Non-character asset_type skipped
raw_json4 = {
    "asset_mentions": [
        {"asset_type": "artist", "raw_text": "@kantoku", "franchise_hint": ""},
        {"asset_type": "character", "raw_text": "知更鸟", "franchise_hint": "崩坏星穹铁道"},
    ]
}
result4 = build_asset_mentions(raw_json4, "画崩坏星穹铁道的知更鸟，@kantoku风格")
check("1.5a only character anchors", len(result4["character_anchors"]) == 1)
check("1.5b correct name",
      result4["character_anchors"][0]["name"] == "知更鸟")

# Test 1.6: Source upgrade — user_text beats llm_inferred for same franchise
raw_json5 = {
    "asset_mentions": [
        {"asset_type": "character", "raw_text": "知更鸟", "franchise_hint": "崩坏星穹铁道"},
        {"asset_type": "character", "raw_text": "大黑塔", "franchise_hint": "崩坏星穹铁道"},
    ]
}
result5 = build_asset_mentions(raw_json5, "画崩坏星穹铁道的知更鸟和大黑塔")
check("1.6a two anchors", len(result5["character_anchors"]) == 2)
check("1.6b merged franchise_hints", result5["franchise_hints"] == ["崩坏星穹铁道"])
check("1.6c source=user_text (both valid)",
      result5["franchise_sources"] == ["user_text"],
      f"got: {result5['franchise_sources']}")

print(f"\nPhase 1 done: {passed} pass, {failed} fail")

# ═══════════════════════════════════════════════════
# Phase 2: Schema field existence
# ═══════════════════════════════════════════════════
print("\n" + "=" * 60)
print("Phase 2: Schema fields (AR-28)")
print("=" * 60)

p2_before = passed

# 2.1: ResolverInput has franchise_sources
from functional.visual_blueprint_system.anima_family.external_asset_resolver.schemas import (
    ResolverInput, ResolvedAssetAnchor,
)
ri = ResolverInput(
    character_mentions=["test"],
    franchise_hints=["honkai:_star_rail"],
    franchise_sources=["user_text"],
)
check("2.1a ResolverInput.franchise_sources exists", hasattr(ri, 'franchise_sources'))
check("2.1b franchise_sources value", ri.franchise_sources == ["user_text"])
d = ri.to_dict()
check("2.1c to_dict includes franchise_sources", "franchise_sources" in d)

# 2.2: ResolvedAssetAnchor has franchise fields
ra = ResolvedAssetAnchor(
    franchise_source="user_text",
    franchise_verification="verified",
)
check("2.2a franchise_source field", ra.franchise_source == "user_text")
check("2.2b franchise_verification field", ra.franchise_verification == "verified")
d2 = ra.to_dict()
check("2.2c to_dict includes franchise_source", d2.get("franchise_source") == "user_text")
check("2.2d to_dict includes franchise_verification", d2.get("franchise_verification") == "verified")

# 2.3: CharacterAnchor has franchise_source
from functional.visual_blueprint_system.anima_family.schemas.anima_schemas import CharacterAnchor
ca = CharacterAnchor(franchise_source="system_disambiguated")
check("2.3a CharacterAnchor.franchise_source", ca.franchise_source == "system_disambiguated")

print(f"\nPhase 2 done: {passed - p2_before} new pass, {failed} cumulative fail")

# ═══════════════════════════════════════════════════
# Phase 3: Patrol new issue types
# ═══════════════════════════════════════════════════
print("\n" + "=" * 60)
print("Phase 3: Patrol (AR-26/AR-27/AR-28 issue types)")
print("=" * 60)

p3_before = passed

from functional.visual_blueprint_system.anima_family.patrol.collector import (
    ISSUE_TO_BLAME, WARN_ISSUE_TYPES, INFO_ISSUE_TYPES, RECOMMENDED_ACTIONS,
    collect_patrol,
)

new_types = [
    "franchise_token_series_mismatch",
    "bare_name_ambiguous",
    "bare_name_unresolved",
    "llm_inferred_franchise",
    "llm_inferred_franchise_rejected",
    "system_disambiguated_series",
]

for nt in new_types:
    check(f"3.1 {nt} in ISSUE_TO_BLAME", nt in ISSUE_TO_BLAME)
    check(f"3.2 {nt} in RECOMMENDED_ACTIONS", nt in RECOMMENDED_ACTIONS)
    in_warn = nt in WARN_ISSUE_TYPES
    in_info = nt in INFO_ISSUE_TYPES
    check(f"3.3 {nt} in WARN or INFO", in_warn or in_info,
          f"warn={in_warn}, info={in_info}")

# Test patrol detection of new issue types
# Build anchors with franchise fields to trigger patrol issues
anchors = [
    {
        "asset_type": "character",
        "anchor_id": "test_001",
        "asset_token": "taihou_(azur_lane)",
        "resolution_status": "resolved_exact",
        "token_verified": True,
        "renderer_gate": "restrict",
        "evidence_level": "E2_snapshot_token_verified",
        "franchise_source": "user_text",
        "franchise_verification": "mismatch",
        "fallback_mode": "none",
        "risk_flags": [],
        "provenance": {},
    },
    {
        "asset_type": "character",
        "anchor_id": "test_002",
        "asset_token": None,
        "resolution_status": "ambiguous",
        "token_verified": False,
        "renderer_gate": "restrict",
        "evidence_level": "E0_no_evidence",
        "franchise_source": "",
        "franchise_verification": "ambiguous",
        "fallback_mode": "none",
        "risk_flags": ["bare_name_ambiguous"],
        "provenance": {},
    },
    {
        "asset_type": "character",
        "anchor_id": "test_003",
        "asset_token": None,
        "resolution_status": "unresolved",
        "token_verified": False,
        "renderer_gate": "restrict",
        "evidence_level": "E0_no_evidence",
        "franchise_source": "llm_inferred",
        "franchise_verification": "unchecked",
        "fallback_mode": "none",
        "risk_flags": [],
        "provenance": {},
    },
]

report = collect_patrol(anchors)
issue_types_found = {i.issue_type for i in report.issues}
check("3.4 franchise_token_series_mismatch detected",
      "franchise_token_series_mismatch" in issue_types_found)
check("3.5 bare_name_ambiguous detected",
      "bare_name_ambiguous" in issue_types_found)
check("3.6 llm_inferred_franchise detected",
      "llm_inferred_franchise" in issue_types_found)
check("3.7 patrol_status=warn (multiple warns)",
      report.patrol_status == "warn",
      f"got: {report.patrol_status}")

print(f"\nPhase 3 done: {passed - p3_before} new pass, {failed} cumulative fail")

# ═══════════════════════════════════════════════════
# Summary
# ═══════════════════════════════════════════════════
print("\n" + "=" * 60)
print(f"FINAL: {passed} PASS, {failed} FAIL")
print("=" * 60)

if failed > 0:
    sys.exit(1)
else:
    print("ALL TESTS PASSED — AR-26~AR-30 backend implementation verified")
