# Node 5 creative_carryover 修复报告

**日期**: 2026-06-01 | **分支**: `audit/sdxl-consolidation-step1` | **Run**: `fc_20260531_233137_6904a1`

---

## 1. Bug 描述

全链路 E2E 首次跑通后，最终 prompt 丢失全部 10 条 `creative_carryover`（TagReviewIR 保留的艺术指导概念），最终 prompt 退化为贫瘠 tag 平铺。

### 修复前最终 prompt（181 chars）

```
masterpiece, best quality, anatomically correct, correct anatomy,
natural hands, 1girl, pink_hair, amber_eyes, yokozuwari, night, lantern,
lineart, pastel_colors, oil_paper_umbrella
```

**千灯夜空的惊艳叙事被削成"粉发琥珀眼女孩+夜晚+灯笼"。** 氛围/构图/光影/色彩脚本全部丢失。

---

## 2. 追因

### 数据流排查（三条链路全部追踪）

```
✅ creative_carryover IN TagReviewIR output    (Node 4: 10 items, allowed=True)
✅ creative_carryover IN PromptAssembleInputV2  (Adapter: correct mapping)
✅ creative_carryover IN Thin LLM user prompt   (_build_phase3_user_prompt: all 10 present)
✅ lite skill INSTRUCTS carryover→units         (Section 4, lines 106-118)
❌ 8B model IGNORES instruction                 (produces 0 carryover units)
```

### 根因

8B 模型在**一次调用中要完成两道性质不同的工序**（tag 规范化 + 自然语言翻译）时顾此失彼：做完第一道（accepted→canonical，9 units 没问题），跳过第二道（carryover→descriptive）。

```
ConceptAssemblyIR.diagnostics.creative_carryover_units: 0  ← 确认
```

---

## 3. 修复方案

### 架构裁决

| 方案 | 判定 | 理由 |
|---|---|---|
| 确定性后注入 | ❌ 不采纳作主力 | 把自然语言原样塞进 prompt = SDXL 吃不消的噪声，"丢失"变"塞垃圾" |
| **拆独立 LLM 调用** | ✅ 采纳 | 治根因（任务过载），8B 单一任务稳（TagReviewIR 减负轮已实证） |
| 确定性兜底 | ✅ 保留作安全网 | 降级为标记化安全网，不当主力 |

### 核心思路

```
修复前: [Thin LLM ×1] accepted + carryover → ConceptAssemblyIR
                                      ↑ 8B 做完第一个跳过第二个

修复后: [Thin LLM Call 1] accepted → canonical units
        [Thin LLM Call 2] carryover → descriptive SDXL-tag units  ← 独立、单一任务
        → Merge → ConceptAssemblyIR
        → [Fallback] 漏掉的 carryover → 标记化注入（安全网）
```

### Call 2 翻译目标

把 LLM-0I 的艺术发散翻译成 SDXL 能消费的氛围/构图/光影 **tag 形态**：

| 输入（自然语言） | 输出（SDXL tag） |
|---|---|
| 灯火与孤影的诗意对峙 | `dramatic lighting, solitary figure, contrast` |
| 中心构图+三分法 | `centered composition, rule of thirds` |
| high-key 暖光 | `high-key lighting, warm dominant` |
| 色彩脚本: 暖橙金 vs 冷靛蓝 | `warm orange and gold, cool indigo blue, color contrast` |
| 诗意留白与克制 | `minimalist composition, negative space, restrained elegance` |

---

## 4. 实施

### 修改文件

**`run_full_chain_e2e.py`** — `node5()` 函数

### 改动清单

1. **新增模块级常量** `_CARRYOVER_SYSTEM_PROMPT`（~80 行）：Call 2 专用 system prompt
   - 单一任务：只翻译 carryover→SDXL tag
   - 内置翻译示例（中→英 tag）
   - carryover_type → unit_type / block 映射表
   - 强调"每项至少 1 unit，不跳过"

2. **新增辅助函数**：
   - `_strip_carryover_section(user_prompt)` — Call 1 前从 user prompt 剥离 carryover 段落
   - `_build_carryover_user_prompt(assembly_input)` — Call 2 专用精简 user prompt（仅 carryover 条目）

3. **`node5()` 调用拆分**：
   - Call 1: 原 system prompt + stripped user prompt → `base_ir`
   - Call 2: 新 system prompt + carryover-only user prompt → `carryover_llm_units`
   - 确定性兜底: `len(llm_units) >= len(items)` → 跳过；否则 source_ref 匹配 + 注入 fallback
   - Merge: re-index unit IDs → `final_ir` → `rec["_concept_assembly_ir"]`

4. **审计字段新增**：
   - `diagnostics.call1_raw_len`, `call1_concept_units`, `call1_carryover_units`
   - `diagnostics.call2_raw_len`, `call2_elapsed`, `call2_llm_units`, `call2_raw_head`
   - `diagnostics.carryover_fallback_count`, `carryover_fallback_skipped`
   - `diagnostics.accepted_tag_units`, `creative_carryover_units`, `carryover_llm_units`, `carryover_fallback_units`
   - Fallback unit reason 字段标记 `CARRYOVER_FALLBACK_RAW: ...`

---

## 5. 验证结果

### Node 5 审计

| 指标 | 修复前 | 修复后 |
|---|---|---|
| Call 1 (accepted→canonical) | 9 units | 9 units |
| Call 2 (carryover→descriptive) | — | **10 units** |
| Fallback 注入 | — | **0**（全覆盖跳过） |
| 总 concept_units | 9 | **19** |
| Call 1 耗时 | ~38s | ~38s |
| Call 2 耗时 | — | ~47s |
| 总耗时 | ~36s | 90.4s |
| Schema validation | PASS | PASS |

### Call 2 LLM 产出（10/10 全部翻译为 SDXL tag 形态）

| # | carryover_type | LLM 翻译 |
|---|---|---|
| 1 | composition_hint | `dramatic lighting, solitary figure, contrast` |
| 2 | lighting_hint | `romantic atmosphere, soft lighting, dreamy mood` |
| 3 | composition_hint | `centered composition, rule of thirds` |
| 4 | lighting_hint | `high-key lighting, warm dominant, subtle shadowing` |
| 5 | art_direction | `warm orange and gold, cool indigo blue, color contrast` |
| 6 | lighting_hint | `lantern backlight, water reflection, rim lighting` |
| 7 | style_hint | `clean line art, soft cel shading, cinematic wide aspect` |
| 8 | art_direction | `minimalist composition, negative space, restrained elegance` |
| 9 | art_direction | `contrast between chaos and calm, serene maiden, bustling background` |
| 10 | composition_hint | `layered depth, foreground ribbons, midground subject, background river and lanterns` |

### 最终 prompt 对比

#### 修复前（181 chars）

```
1girl, pink_hair, amber_eyes, yokozuwari, night, lantern,
lineart, pastel_colors, oil_paper_umbrella
```

#### 修复后 — positive_g（653 chars）

```
masterpiece, best quality, anatomically correct, correct anatomy, natural hands,
romantic atmosphere, soft lighting, dreamy mood,
contrast between chaos and calm, serene maiden, bustling background,
centered composition, rule of thirds, layered depth
BREAK foreground ribbons, midground subject, background river and lanterns,
high-key lighting, warm dominant, subtle shadowing,
lantern backlight, water reflection, rim lighting,
dramatic lighting, solitary figure, contrast,
warm orange and gold, cool indigo blue
BREAK color contrast, clean line art, soft cel shading, cinematic wide aspect,
minimalist composition, negative space, restrained elegance
```

#### 修复后 — positive_l（238 chars）

```
masterpiece, best quality, anatomically correct, correct anatomy, natural hands,
1girl, pink_hair, amber_eyes, yokozuwari, night, lantern,
lineart, pastel_colors, clean line art, soft cel shading, cinematic wide aspect,
oil_paper_umbrella
```

### 各维度覆盖

| 维度 | 修复前 | 修复后 |
|---|---|---|
| 主体 | ✅ 1girl, pink_hair, amber_eyes | ✅ 不变 |
| 场景 | ✅ night, lantern | ✅ + romantic atmosphere, dreamy mood, serene maiden, bustling background |
| 构图 | ❌ | ✅ centered composition, rule of thirds, layered depth, foreground/midground/background |
| 光影 | ❌ | ✅ high-key lighting, lantern backlight, water reflection, rim lighting, dramatic lighting |
| 色彩 | ❌ | ✅ warm orange and gold, cool indigo blue, color contrast |
| 风格 | ❌ | ✅ clean line art, soft cel shading, cinematic wide aspect, minimalist composition, negative space, restrained elegance |
| 物件 | ✅ oil_paper_umbrella | ✅ 不变 |

---

## 6. 全链路逐节点审计

### 6.1 总览

| # | node_id | type | elapsed | llm | skill_file | model | 关键指标 |
|---|---|---|---|---|---|---|---|
| 1 | intent_blueprint | llm | 161.1s | ✅ | `intent_core.zh.md` | model-instruct.gguf | 23 concepts, director_notes ✓ |
| 2 | blueprint_sanitizer | deterministic | 0.006s | — | — | — | 1 action (sdxl_pollution: removed blur) |
| 3 | blueprint_critic | llm | 166.0s | ✅ | `critic_core.zh.md` | model-instruct.gguf | passthrough (version hallucination P3) |
| 4 | tag_retrieve_review | llm | 153.0s | ✅ | `tag_review_ir.lite.en.md` | model-instruct.gguf | 9 acc / 6 rej / 10 carryover, 35 retrieved, ~10.8K tokens |
| 5 | prompt_assemble | llm | 90.4s | ✅ | `prompt_assemble.lite.en.md` | model-instruct.gguf | 19 units (9+10), split-call, 0 fallback |
| 6 | renderer | renderer | 0.008s | — | — | — | 653/238 chars, 0 trimmed |
| 7 | linter | linter | 0.000s | — | — | — | skipped (no assembly_input) |

| 合计 | | | **570.6s (9.5min)** | | | | |
| LLM 节点 | | | 570.6s | | | | |
| 确定性节点 | | | 0.014s | | | | |

### 6.2 各节点详细诊断

#### Node 1 — intent_blueprint (LLM-0I)
```
skill:    intent_core.zh.md (l tier, zh)
model:    model-instruct.gguf @ http://192.168.0.102:8080
elapsed:  161.1s
output:   23 key_concepts, director_notes ✓
schema:   PASS
```

#### Node 2 — blueprint_sanitizer (deterministic)
```
elapsed:  0.006s
rules:    [sdxl_pollution]
actions:  1 — [sdxl_pollution] panoramic_narrative.en: removed ['blur']
changed:  True
```

#### Node 3 — blueprint_critic (LLM)
```
skill:    critic_core.zh.md
model:    model-instruct.gguf @ http://192.168.0.102:8080
elapsed:  166.0s
status:   passthrough (total_issues=0, version hallucination 1.2.0→1.0.0)
schema:   WARN (known P3)
```

#### Node 4 — tag_retrieve_review (LLM-1 + tool-calling)
```
skill:    tag_review_ir.lite.en.md
model:    model-instruct.gguf @ http://192.168.0.102:8080
elapsed:  153.0s
retrieved: 35 tags (debloated: slim tags + trimmed evidence)
token est: sys=5162, user=4952, tools=657, total≈10771
output:   9 accepted / 6 rejected / 10 carryover (lite format)
tools:    used (search_by_concept, lookup_tag, verify_canonical, fetch_wiki)
```

#### Node 5 — prompt_assemble (Thin LLM, split-call) 🔧
```
skill:    prompt_assemble.lite.en.md (Call 1) + _CARRYOVER_SYSTEM_PROMPT (Call 2)
model:    model-instruct.gguf @ http://192.168.0.102:8080
elapsed:  90.4s total
  Call 1: ~38s, raw=4845 chars → 9 canonical units
  Call 2: ~47s, raw=6817 chars → 10 descriptive units
  Merge:  0 fallback (LLM全覆盖)
output:   19 units (9 canonical + 10 descriptive SDXL-tag), schema PASS
```

#### Node 6 — renderer (deterministic)
```
elapsed:  0.008s
output:   positive_g=653 chars, positive_l=238 chars
trimmed:  0 units, core_overflow=False
```

#### Node 7 — linter (deterministic)
```
elapsed:  0.000s
status:   skipped (no assembly_input passed — known gap P2)
```

### 6.3 已知遗留

| ID | 描述 | 优先级 |
|---|---|---|
| P3-CRITIC-VERSION | Critic 输出 `meta.version: "1.2.0"`，schema 要求 `"1.0.0"` | P3 |
| P2-LINTER-INPUT | Node 7 linter 未传 assembly_input（step7 写死 `None`） | P2 |
| P2-YOKOZUWARI | "侧坐于画舫之畔" 匹配到 `yokozuwari`（横向座り），语义不完全匹配 | P2 |

---

## 7. 结论

- **根因**: 8B 一次调用塞两道工序 → 做完简单的跳过复杂的
- **正解**: 拆成两个独立 LLM 调用（单一任务，8B 稳）
- **效果**: 10/10 carryover 由 LLM 翻译为 SDXL 氛围/构图/光影 tag，0 fallback
- **最终 prompt**: 从 181 chars 贫瘠平铺 → 653 chars 带完整艺术指导
- **核心原则守住**: carryover 是加法哲学主线的化身，修法本身没有成为另一种减法

---

*修复依据: [NODE5_CARRYOVER_FIX_COMMAND.md](NODE5_CARRYOVER_FIX_COMMAND.md)*
