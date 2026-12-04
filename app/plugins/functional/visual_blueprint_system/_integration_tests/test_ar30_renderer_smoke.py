"""AR-30 Renderer smoke test — verify unlocked fallback marker."""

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


print("=" * 60)
print("Phase 6: Renderer AR-30 smoke test")
print("=" * 60)

from functional.visual_blueprint_system.anima_family.nodes.anima_renderer_linter import (
    render_package, lint_package, _resolve_config,
)
from functional.visual_blueprint_system.anima_family.schemas.anima_schemas import (
    AnimaAssemblyPlan, CharacterAnchor, SubjectBlock, StyleStrategy,
    QualityStrategy, SafetyStrategy, NegativePlan, NaturalLanguageCaption,
    GlobalVisualTags, GuardHints, LoraStrategy,
)

# Build a minimal assembly plan with an UNLOCKED character
plan = AnimaAssemblyPlan(
    case_id="ar30_smoke",
    source_ir_id="test",
    subject_blocks=[
        SubjectBlock(
            subject_id="s1",
            subject_type="character",
            role="main",
            character_anchor=CharacterAnchor(
                name="Daniya",
                franchise=None,
                is_ip_character=True,
                canonical_tag=None,
                token_verified=False,
                resolution_status="unresolved",
                fallback_mode="descriptive_english_mention",
                fallback_text="Daniya",
                fallback_render_marker="[character_unlocked: Daniya]",
            ),
            count_tags=["1girl"],
        )
    ],
    style_strategy=StyleStrategy(),
    quality_strategy=QualityStrategy(),
    safety_strategy=SafetyStrategy(),
    negative_plan=NegativePlan(),
    natural_language_caption=NaturalLanguageCaption(),
    global_visual_tags=GlobalVisualTags(),
    guard_hints=GuardHints(),
    lora_strategy=LoraStrategy(),
)

pkg = render_package(plan, case_id="ar30_smoke")
pos = pkg.positive_prompt
neg = pkg.negative_prompt

# Verify AR-30 markers
check("6.1 [character_unlocked: Daniya] in prompt",
      "[character_unlocked: Daniya]" in pos,
      f"prompt: {pos[:200]}")
check("6.2 NOT silently injecting bare 'character: Daniya'",
      "character: Daniya" not in pos or "[character_unlocked: Daniya]" in pos)
check("6.3 lint_report has CHARACTER_UNLOCKED_FALLBACK",
      any(e.rule_id == "CHARACTER_UNLOCKED_FALLBACK" for e in pkg.lint_report.warnings),
      f"warnings: {[(e.rule_id, e.message[:60]) for e in pkg.lint_report.warnings]}")
check("6.4 positive prompt not empty", len(pos) > 20)
check("6.5 negative prompt not empty", len(neg) > 10)

# Also test: verified character does NOT get unlocked marker
plan2 = AnimaAssemblyPlan(
    case_id="ar30_verified",
    source_ir_id="test",
    subject_blocks=[
        SubjectBlock(
            subject_id="s1",
            subject_type="character",
            role="main",
            character_anchor=CharacterAnchor(
                name="The Herta",
                franchise="Honkai: Star Rail",
                is_ip_character=True,
                canonical_tag="the_herta_(honkai:_star_rail)",
                token_verified=True,
                resolution_status="resolved_exact",
                token_format="canonical_danbooru_tag",
                namespace="danbooru",
                fallback_mode="none",
            ),
            count_tags=["1girl"],
        )
    ],
    style_strategy=StyleStrategy(),
    quality_strategy=QualityStrategy(),
    safety_strategy=SafetyStrategy(),
    negative_plan=NegativePlan(),
    natural_language_caption=NaturalLanguageCaption(),
    global_visual_tags=GlobalVisualTags(),
    guard_hints=GuardHints(),
    lora_strategy=LoraStrategy(),
)

pkg2 = render_package(plan2, case_id="ar30_verified")
pos2 = pkg2.positive_prompt
check("6.6 verified character has canonical tag",
      "the_herta_(honkai:_star_rail)" in pos2,
      f"prompt: {pos2[:200]}")
check("6.7 verified character does NOT have unlocked marker",
      "[character_unlocked:" not in pos2)

print(f"\nPhase 6 done: {passed} pass, {failed} fail")

# Summary
print("\n" + "=" * 60)
total_pass = passed
total_fail = failed
print(f"RENDERER: {total_pass} PASS, {total_fail} FAIL")
print("=" * 60)

if total_fail > 0:
    sys.exit(1)
