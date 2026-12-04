---
skill_id: tsubaki_family_base
skill_type: core
compatible_families: [tsubaki]
priority: 0.95
activate_when:
  - asset_pack.checkpoint.architecture.family in ["tsubaki"]
  - target_engine == "tsubaki"
  - dimensions.style.values.model_family_hint in ["tsubaki"]
verified_by_user: false
verified_recipes_tested: 0
author: project_maintainer
version: 0.1
last_updated: 2026-10-14
---

# Tsubaki Family Base · Tsubaki族模型基础提示词规则（明确分发占位版）

> **This Skill is MANDATORY for any creation targeting Tsubaki family.**
>
> 本文件当前为 **SPEC_PLACEHOLDER / 明确分发占位**：Tsubaki 专属质量栈、画师格式、负向基线尚未经本地实测，**不得挪用 sdxl_family_base，也不得把 Tsubaki 当 Pony 处理**。
> 本 skill 的存在意义是让 SkillRouter 有明确分支可分发，让 Translator 有独立类可覆盖，让未来实测只需改这一个文件。

---

## §1 · 当前状态（诚实声明，LLM MUST READ）

- `version: 0.1` + `verified_by_user: false` = 本 skill 未验证。
- 在专属实测回填前，本 skill 执行 **SDXL 兼容保守基线**（§2–§5），目标是“不断裂、不污染、不编造”，而不是“最优”。
- 任何对 Tsubaki 专属语法的断言（如特殊质量词、特殊画师前缀）**禁止编造**；拿不准走保守基线，并在 reasoning 中声明 `tsubaki_spec_pending`。

## §2 · 保守基线排序（实测回填前执行此版）

```
[质量栈] → [人数] → [角色] → [外观] → [服装] → [表情] → [姿态/构图] → [场景] → [光影] → [风格]
```

## §3 · 保守基线质量栈（待替换）

```
masterpiece, best quality, high resolution
```

- 人数紧随其后：`1girl` / `1boy` / `2girls` / `solo`。
- **禁止**擅自套用 `score_9`（Pony）或 `very aesthetic`（NovelAI）或 `@画师`（Anima）。待实测确定 Tsubaki 真实质量词后替换本节。
- 画师格式在实测前：用裸标签（如 `kantoku`），禁止 `@` 前缀，禁止 `by` 断言为官方。

## §4 · 保守基线语法

- 逗号分隔 Danbooru tag，全小写；角色名 `name (series)` 明文括号。
- 权重范围 0.5–1.6，禁止嵌套权重。
- 分辨率必须 ≥768 短边；`512x512` 禁止。

## §5 · 保守基线负向

```
lowres, bad anatomy, bad hands, text, error, missing fingers, extra digits,
cropped, worst quality, low quality, jpeg artifacts, signature, watermark, blurry
```

- 精简 10–15 个；不得堆 SDXL 古神长串，也不得照搬 Pony score 负向。

## §6 · 实测回填清单（架构师/画师待办）

- [ ] Tsubaki 真实质量栈（跑 3 组 A/B：本基线 vs 候选栈）
- [ ] 画师格式（裸标签 / `by` / `@` 三选一实测）
- [ ] 负向敏感度（加长串是否伤风格）
- [ ] 推荐 Sampler/Steps/CFG/VAE/CLIP Skip
- [ ] 回填后本文件升 `version: 1.0`，`verified_by_user: true`

## §7 · LLM 自检清单

- [ ] 是否声明了 `tsubaki_spec_pending`（未验证即诚实声明）？
- [ ] 是否误用了 score_9 / @画师 / very aesthetic？
- [ ] 用户原话是否逐字保留？
- [ ] 是否输出了可复测的完整 prompt（供回填 A/B 用）？

---

**版本历史**
- v0.1 (2026-10-14) · 首版：明确分发占位，SDXL 兼容保守基线。待实测升 1.0。

**验证状态**
- [ ] Tsubaki 保守基线跑通验证
- [ ] Tsubaki 专属质量栈实测回填
