# Internal Pre-A/B Gate v2 Report

> Auto-generated from 21 gate JSONL records
> SDXL v2 path: Sanitizer → Critic → TagReviewIR → PromptAssemble
> All table data derived from machine fields — zero hand-writing

## 1. Gate Summary

| Metric | Value |
|---|---|
| Total samples | 21 |
| Normal pool (eligible for A/B) | 21 |
| Excluded pool (NOT eligible) | 0 |
| PromptAssemble fallback count | 0 |
| Raw JSON leak count | 0 |
| Empty prompt count | 0 |
| Profile wrong count | 0 |
| Profile hard fail count | 0 |
| Sanitizer applied | 21/21 |
| Sanitizer failed | 0/21 |
| Critic applied | 21/21 |
| Critic failed | 0/21 |
| Middle guards bypassed | 0/21 |
| Baseline applied | 21/21 |
| Baseline trimmed | 0/21 |
| Avg coverage ratio | 0.638 |
| Elapsed total | 881s |

## 2. Excluded Pool

No samples excluded from A/B pool.

## 3. Profile Correctness

| Sample ID | Expected | Actual | Correct | Hard Fail | Reason |
|---|---|---|---|---|---|
| pony_single_001 | pony_v6 | pony_v6 | OK | — | — |
| pony_single_002 | pony_v6 | pony_v6 | OK | — | — |
| pony_single_003 | pony_v6 | pony_v6 | OK | — | — |
| pony_multi_001 | pony_v6 | pony_v6 | OK | — | — |
| pony_multi_002 | pony_v6 | pony_v6 | OK | — | — |
| pony_multi_003 | pony_v6 | pony_v6 | OK | — | — |
| ill_single_001 | illustrious_noobai | illustrious_noobai | OK | — | — |
| ill_single_002 | illustrious_noobai | illustrious_noobai | OK | — | — |
| ill_single_003 | illustrious_noobai | illustrious_noobai | OK | — | — |
| ill_scene_001 | illustrious_noobai | illustrious_noobai | OK | — | — |
| ill_scene_002 | illustrious_noobai | illustrious_noobai | OK | — | — |
| ill_scene_003 | illustrious_noobai | illustrious_noobai | OK | — | — |
| vanilla_001 | vanilla_sdxl | vanilla_sdxl | OK | — | — |
| vanilla_002 | vanilla_sdxl | vanilla_sdxl | OK | — | — |
| vanilla_003 | vanilla_sdxl | vanilla_sdxl | OK | — | — |
| complex_001 | pony_v6 | pony_v6 | OK | — | — |
| complex_002 | illustrious_noobai | illustrious_noobai | OK | — | — |
| complex_003 | pony_v6 | pony_v6 | OK | — | — |
| slang_001 | pony_v6 | pony_v6 | OK | — | — |
| slang_002 | vanilla_sdxl | vanilla_sdxl | OK | — | — |
| vanilla_004 | vanilla_sdxl | vanilla_sdxl | OK | — | — |

## 4. Per-Sample Status

| Sample ID | Profile | PromptAssemble | Fallback | Empty | Excluded | Cov | FP | Suspicious | Crit Def |
|---|---|---|---|---|---|---|---|---|---|
| pony_single_001 | pony_v6 | ok | — | — | — | 0.75 | 0 | 0 | 0 |
| pony_single_002 | pony_v6 | ok | — | — | — | 0.33 | 0 | 0 | 0 |
| pony_single_003 | pony_v6 | ok | — | — | — | 0.83 | 0 | 0 | 0 |
| pony_multi_001 | pony_v6 | ok | — | — | — | 0.62 | 0 | 1 | 0 |
| pony_multi_002 | pony_v6 | ok | — | — | — | 0.86 | 0 | 0 | 0 |
| pony_multi_003 | pony_v6 | ok | — | — | — | 0.67 | 0 | 0 | 0 |
| ill_single_001 | illustrious_noobai | ok | — | — | — | 0.83 | 0 | 0 | 0 |
| ill_single_002 | illustrious_noobai | ok | — | — | — | 0.67 | 0 | 0 | 0 |
| ill_single_003 | illustrious_noobai | ok | — | — | — | 1.00 | 0 | 0 | 0 |
| ill_scene_001 | illustrious_noobai | ok | — | — | — | 0.86 | 0 | 0 | 0 |
| ill_scene_002 | illustrious_noobai | ok | — | — | — | 0.33 | 0 | 0 | 0 |
| ill_scene_003 | illustrious_noobai | ok | — | — | — | 0.60 | 0 | 0 | 0 |
| vanilla_001 | vanilla_sdxl | ok | — | — | — | 0.67 | 0 | 0 | 0 |
| vanilla_002 | vanilla_sdxl | ok | — | — | — | 0.71 | 0 | 0 | 0 |
| vanilla_003 | vanilla_sdxl | ok | — | — | — | 0.40 | 0 | 0 | 0 |
| complex_001 | pony_v6 | ok | — | — | — | 0.67 | 0 | 0 | 0 |
| complex_002 | illustrious_noobai | ok | — | — | — | 0.29 | 0 | 0 | 0 |
| complex_003 | pony_v6 | ok | — | — | — | 0.83 | 0 | 0 | 0 |
| slang_001 | pony_v6 | ok | — | — | — | 0.60 | 0 | 0 | 0 |
| slang_002 | vanilla_sdxl | ok | — | — | — | 0.20 | 0 | 0 | 0 |
| vanilla_004 | vanilla_sdxl | ok | — | — | — | 0.67 | 0 | 0 | 0 |

## 5. Coverage Ratio

- **Average**: 0.638
- **Lowest 5**:
  - slang_002: 0.200
  - complex_002: 0.286
  - pony_single_002: 0.333
  - ill_scene_002: 0.333
  - vanilla_003: 0.400

## 7. Suspicious Tag Hits (Rule-Based)

| Sample ID | Tag | Severity | Reason |
|---|---|---|---|
| pony_multi_001 | `yaoi` | medium | BL/yaoi tag without explicit yaoi/BL/male-romance intent |

## 9. Samples Requiring Manual Collapse Assessment

All samples require visual inspection. Priority order:

- **pony_multi_001** (priority=2): —
- **pony_single_001** (priority=0): —
- **pony_single_002** (priority=0): —
- **pony_single_003** (priority=0): —
- **pony_multi_002** (priority=0): —
- **pony_multi_003** (priority=0): —
- **ill_single_001** (priority=0): —
- **ill_single_002** (priority=0): —
- **ill_single_003** (priority=0): —
- **ill_scene_001** (priority=0): —
- **ill_scene_002** (priority=0): —
- **ill_scene_003** (priority=0): —
- **vanilla_001** (priority=0): —
- **vanilla_002** (priority=0): —
- **vanilla_003** (priority=0): —
- **complex_001** (priority=0): —
- **complex_002** (priority=0): —
- **complex_003** (priority=0): —
- **slang_001** (priority=0): —
- **slang_002** (priority=0): —
- **vanilla_004** (priority=0): —

## 10. Gate Verdict

### Pass Conditions

- [x] Fallback rate 0% <= 25% threshold
- [x] Empty prompt rate 0% <= 10% threshold
- [x] Zero raw JSON leaks
- [x] Zero profile hard fails
- [x] Average coverage 0.638 >= 0.40

### Fail Conditions


### Verdict: **CONDITIONALLY READY** for Phase 3 manual collapse assessment; not yet cleared for formal human A/B.

Current gate is an **automated prompt readiness gate**, not an image quality gate.
All automated prompt checks pass. Proceed to Phase 3 image generation + collapse assessment.


---

*Report generated by run_internal_pre_ab_gate.py — 21 samples*