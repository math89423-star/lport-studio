# Phase 1.1 Smoke Test Summary

> Auto-generated from 5 smoke diagnostic JSONs
> **Golden rule**: all table cells derived from JSON machine fields, not hand-written

## Overview

| Metric | Value |
|---|---|
| Total smokes | 5 |
| LLM-2 OK | 5 |
| LLM-2 fallback | 0 |
| Excluded from A/B pool | 0 |
| Raw JSON leak | 0 |

## Per-Intent Summary

| Intent | Profile | LLM-2 Status | Fallback | Excluded | Exclude Reasons | Pos chars | Neg chars | Coverage | FP detected |
|---|---|---|---|---|---|---|---|---|---|
| pony_rooftop | pony_v6 | ok | — | — | — | 206 | 324 | 0.60 | — |
| pony_beach | pony_v6 | ok | — | — | — | 211 | 284 | 0.78 | — |
| illustrious_dress | illustrious_noobai | ok | — | — | — | 184 | 376 | 0.67 | — |
| vanilla_cyberpunk | vanilla_sdxl | ok | — | — | — | 188 | 382 | 0.57 | — |
| multi_cafe | vanilla_sdxl | ok | — | — | — | 211 | 386 | 0.50 | living_room, house, hat |

## pony_rooftop

### Final Prompt

- **Positive** (206 chars, ~51 tokens):
  ```
  score_9, score_8_up, score_7_up, anatomically correct, correct anatomy, natural hands, 1girl, blue_hair, back, holding, dynamic_pose, night, city, night_sky, backlighting, shadow, glowing, umbrella, rooftop
  ```
- **Negative** (324 chars, ~81 tokens):
  ```
  ugly, deformed, disfigured, bad anatomy, bad hands, bad fingers, missing fingers, extra fingers, extra digits, fewer digits, mutated hands, deformed hands, bad proportions, malformed limbs, extra limbs, missing limbs, blurry, watermark, signature, text, low_quality, worst_quality, lowres, bad drawing, cartoon, anime, manga
  ```

### LLM-2 Status

| Field | Value |
|---|---|
| status | `ok` |
| fallback_used | False |
| fallback_reason | — |
| raw_json_leak | False |

### A/B Pool Exclusion

- **exclude_from_ab_normal_pool**: False
- **exclude_reasons**: [] (not excluded)

### Anti-Collapse Negative

| Field | Value |
|---|---|
| baseline_applied | True |
| baseline_token_count | 20 |
| llm_negative_token_count | 7 |
| embedding_negative_count | 0 |
| baseline_exempt_from_short_cap | True |
| was_baseline_trimmed | False |

### Quality Proxy

| Field | Value |
|---|---|
| intent_key_concepts | ['blue hair', 'short hair', 'girl', '1girl', 'city rooftop', 'night', 'backlit', 'city lights', 'holding umbrella', 'dynamic composition'] |
| covered_key_concepts | ['blue hair', 'girl', '1girl', 'city rooftop', 'night', 'holding umbrella'] |
| missing_key_concepts | ['short hair', 'backlit', 'city lights', 'dynamic composition'] |
| possible_false_positives | [] |
| detected_false_positives | [] |
| coverage_ratio | 0.6 |

### LLM-1

- status: `ok`
- accepted: 11, wrong: 0, unknown: 0, miss: 2

### Canonical Sweep

- checkpoint_profile: `pony_v6`
- profile_selection_mode: `manual`
- profile_selection_warning: False
- canonical_blocks: []
- destructive_removed: []
- verification_unavailable: []
- requires_explicit_intent: []

---

## pony_beach

### Final Prompt

- **Positive** (211 chars, ~52 tokens):
  ```
  score_9, score_8_up, score_7_up, anatomically correct, correct anatomy, natural hands, 2girls, happy, running, beach, sunset, ocean, sunlight, yaoi, glowing, luminous, light_particles, photo, wind, blowing, hair
  ```
- **Negative** (284 chars, ~71 tokens):
  ```
  ugly, deformed, disfigured, bad anatomy, bad hands, bad fingers, missing fingers, extra fingers, extra digits, fewer digits, mutated hands, deformed hands, bad proportions, malformed limbs, extra limbs, missing limbs, blurry, watermark, signature, text, low_quality, poorly drawn face
  ```

### LLM-2 Status

| Field | Value |
|---|---|
| status | `ok` |
| fallback_used | False |
| fallback_reason | — |
| raw_json_leak | False |

### A/B Pool Exclusion

- **exclude_from_ab_normal_pool**: False
- **exclude_reasons**: [] (not excluded)

### Anti-Collapse Negative

| Field | Value |
|---|---|
| baseline_applied | True |
| baseline_token_count | 20 |
| llm_negative_token_count | 2 |
| embedding_negative_count | 0 |
| baseline_exempt_from_short_cap | True |
| was_baseline_trimmed | False |

### Quality Proxy

| Field | Value |
|---|---|
| intent_key_concepts | ['2girls', 'two characters', 'beach', 'sunset', 'running', 'telephoto lens', 'wind', 'hair', 'happy'] |
| covered_key_concepts | ['2girls', 'beach', 'sunset', 'running', 'wind', 'hair', 'happy'] |
| missing_key_concepts | ['two characters', 'telephoto lens'] |
| possible_false_positives | [] |
| detected_false_positives | [] |
| coverage_ratio | 0.778 |

### LLM-1

- status: `ok`
- accepted: 17, wrong: 0, unknown: 0, miss: 2

### Canonical Sweep

- checkpoint_profile: `pony_v6`
- profile_selection_mode: `manual`
- profile_selection_warning: False
- canonical_blocks: []
- destructive_removed: []
- verification_unavailable: []
- requires_explicit_intent: []

---

## illustrious_dress

### Final Prompt

- **Positive** (184 chars, ~46 tokens):
  ```
  masterpiece, best quality, amazing quality, very aesthetic, anatomically correct, correct anatomy, natural hands, 1girl, dress, back, window, indoors, watercolor_(medium), backlighting
  ```
- **Negative** (376 chars, ~94 tokens):
  ```
  lowres, bad quality, worst quality, bad anatomy, bad proportions, bad perspective, bad hands, bad fingers, missing fingers, extra fingers, extra digits, fewer digits, mutated hands, deformed hands, bad limbs, malformed limbs, extra limbs, missing limbs, blurry, jpeg artifacts, signature, watermark, artist name, username, logo, text, low_quality, worst_quality, noisy, grainy
  ```

### LLM-2 Status

| Field | Value |
|---|---|
| status | `ok` |
| fallback_used | False |
| fallback_reason | — |
| raw_json_leak | False |

### A/B Pool Exclusion

- **exclude_from_ab_normal_pool**: False
- **exclude_reasons**: [] (not excluded)

### Anti-Collapse Negative

| Field | Value |
|---|---|
| baseline_applied | True |
| baseline_token_count | 26 |
| llm_negative_token_count | 4 |
| embedding_negative_count | 0 |
| baseline_exempt_from_short_cap | True |
| was_baseline_trimmed | False |

### Quality Proxy

| Field | Value |
|---|---|
| intent_key_concepts | ['1girl', 'white dress', 'indoor', 'window', 'soft backlight', 'watercolor'] |
| covered_key_concepts | ['1girl', 'indoor', 'window', 'watercolor'] |
| missing_key_concepts | ['white dress', 'soft backlight'] |
| possible_false_positives | [] |
| detected_false_positives | [] |
| coverage_ratio | 0.667 |

### LLM-1

- status: `ok`
- accepted: 21, wrong: 0, unknown: 0, miss: 1

### Canonical Sweep

- checkpoint_profile: `illustrious_noobai`
- profile_selection_mode: `manual`
- profile_selection_warning: False
- canonical_blocks: []
- destructive_removed: []
- verification_unavailable: []
- requires_explicit_intent: []

---

## vanilla_cyberpunk

### Final Prompt

- **Positive** (188 chars, ~47 tokens):
  ```
  masterpiece, best quality, anatomically correct, correct anatomy, natural hands, solo, standing, night, rain, wide_shot, cyberpunk, glowing, light_particles, low_angle, neon_lights, street
  ```
- **Negative** (382 chars, ~95 tokens):
  ```
  lowres, bad anatomy, bad hands, bad fingers, missing fingers, extra fingers, extra digits, fewer digits, mutated hands, deformed hands, poorly drawn hands, bad proportions, deformed, mutated, malformed limbs, extra limbs, missing limbs, blurry, jpeg artifacts, watermark, signature, text, poorly drawn face, low quality, worst quality, ugly, disfigured, cartoon, anime, illustration
  ```

### LLM-2 Status

| Field | Value |
|---|---|
| status | `ok` |
| fallback_used | False |
| fallback_reason | — |
| raw_json_leak | False |

### A/B Pool Exclusion

- **exclude_from_ab_normal_pool**: False
- **exclude_reasons**: [] (not excluded)

### Anti-Collapse Negative

| Field | Value |
|---|---|
| baseline_applied | True |
| baseline_token_count | 22 |
| llm_negative_token_count | 8 |
| embedding_negative_count | 0 |
| baseline_exempt_from_short_cap | True |
| was_baseline_trimmed | False |

### Quality Proxy

| Field | Value |
|---|---|
| intent_key_concepts | ['cyberpunk', 'street', 'neon lights', 'rainy night', 'low-angle shot', 'solo', '1 person'] |
| covered_key_concepts | ['cyberpunk', 'street', 'neon lights', 'solo'] |
| missing_key_concepts | ['rainy night', 'low-angle shot', '1 person'] |
| possible_false_positives | [] |
| detected_false_positives | [] |
| coverage_ratio | 0.571 |

### LLM-1

- status: `ok`
- accepted: 8, wrong: 6, unknown: 0, miss: 3

### Canonical Sweep

- checkpoint_profile: `vanilla_sdxl`
- profile_selection_mode: `unknown_or_default`
- profile_selection_warning: True
- canonical_blocks: []
- destructive_removed: []
- verification_unavailable: []
- requires_explicit_intent: []

---

## multi_cafe

### Final Prompt

- **Positive** (211 chars, ~52 tokens):
  ```
  masterpiece, best quality, anatomically correct, correct anatomy, natural hands, 3girls, multiple_girls, cake, coffee, cake_slice, teacup, hat, table, chocolate, indoors, living_room, house, cafe, depth_of_field
  ```
- **Negative** (386 chars, ~96 tokens):
  ```
  lowres, bad anatomy, bad hands, bad fingers, missing fingers, extra fingers, extra digits, fewer digits, mutated hands, deformed hands, poorly drawn hands, bad proportions, deformed, mutated, malformed limbs, extra limbs, missing limbs, blurry, jpeg artifacts, watermark, signature, text, low_quality, worst_quality, low_res, grainy, jpeg_artifacts, cartoonish, anime_style, digital_art
  ```

### LLM-2 Status

| Field | Value |
|---|---|
| status | `ok` |
| fallback_used | False |
| fallback_reason | — |
| raw_json_leak | False |

### A/B Pool Exclusion

- **exclude_from_ab_normal_pool**: False
- **exclude_reasons**: [] (not excluded)

### Anti-Collapse Negative

| Field | Value |
|---|---|
| baseline_applied | True |
| baseline_token_count | 22 |
| llm_negative_token_count | 8 |
| embedding_negative_count | 0 |
| baseline_exempt_from_short_cap | True |
| was_baseline_trimmed | False |

### Quality Proxy

| Field | Value |
|---|---|
| intent_key_concepts | ['3girls', 'three people', 'cafe interior', 'chatting', 'cake', 'coffee', 'warm lighting', 'depth of field'] |
| covered_key_concepts | ['3girls', 'cake', 'coffee', 'depth of field'] |
| missing_key_concepts | ['three people', 'cafe interior', 'chatting', 'warm lighting'] |
| possible_false_positives | ['living_room', 'house', 'hat'] |
| detected_false_positives | ['living_room', 'house', 'hat'] |
| coverage_ratio | 0.5 |

### LLM-1

- status: `ok`
- accepted: 21, wrong: 0, unknown: 0, miss: 3

### Canonical Sweep

- checkpoint_profile: `vanilla_sdxl`
- profile_selection_mode: `unknown_or_default`
- profile_selection_warning: True
- canonical_blocks: []
- destructive_removed: []
- verification_unavailable: []
- requires_explicit_intent: []

---
