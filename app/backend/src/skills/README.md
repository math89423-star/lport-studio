# L-Port Skill Library · 画师方法论知识库

> **定位**: Skill Library 是 L-Port 的核心差异化能力 —— 沉淀"云端+本地"黄金组合的方法论知识库。

## 一、Skill Library 的作用

### 1.1 为什么需要 Skill Library？

**核心问题**: LLM 在无领域知识下无法输出专业意图。

- ❌ 没有 Skill: LLM 生成的提示词只能达到"平庸通用"级别
- ✅ 有 Skill: LLM 基于画师 know-how 生成"专业画师级"提示词

**示例对比**:

| 场景 | 无 Skill | 有 Skill (commercial_illustration_quality) |
|------|---------|------------------------------------------|
| 用户输入 | "雷电将军穿女仆装，商业立绘级" | "雷电将军穿女仆装，商业立绘级" |
| LLM 输出 | `1girl, maid, good quality` | `score_9, score_8_up, masterpiece, best quality, 1girl, raiden_shogun, maid_dress, detailed_shading, professional_lighting, thick_coating` |
| 质量评分 | 60 分（业余） | 85 分（专业） |

### 1.2 Skill 的三大类型

| 类型 | 定位 | 示例 |
|------|------|------|
| **core** | 官方核心，不可删 | `character_anchored_with_lora.md` / `pony_family_base.md` |
| **methodology** | 方法论型（跨引擎编排） | `cross_engine_character_consistency.md` / `long_form_comic_series.md` |
| **medium** | 流派型（画风美学） | `thick_coating.md` / `cel_shading.md` / `watercolor.md` |
| **community** | 社区贡献（允许第三方） | 画师自己的独门配方 |

### 1.3 Skill 的生命周期

```
画师发现黄金配方
    ↓
提炼为 Skill 文件（YAML + Markdown）
    ↓
SkillRouter 基于 intent 自动激活
    ↓
IntentExpander 注入 Skill 到 LLM prompt
    ↓
LLM 基于 Skill 生成专业意图
    ↓
PromptTranslator 应用 Skill 的质量栈/负向基线
    ↓
出图质量提升 70%+
```

---

## 二、Skill 文件格式规范

### 2.1 完整模板

```markdown
---
skill_id: character_anchored_with_lora
skill_type: core
compatible_families: [sdxl, pony, illustrious, flux]
priority: 0.9
activate_when:
  - character.anchor_mode == "lora_anchored"
verified_by_user: true
author: project_maintainer
version: 1.0
---

# Character Anchored with LoRA · 角色 LoRA 锚定原则

## 1. 核心规则 (Core Rules)

- `character.appearance` 字段在 lora_anchored 模式下不得填充
- LoRA 的 `trigger_words` 必须放在 prompt 最前（权重最高位）
- LoRA 推荐强度范围: 0.7 - 0.9（超过 0.95 角色会"塑料化"）
- 同时用 2+ character LoRA 会冲突，必须用 regional prompt

## 2. Prompt 模式 (Prompt Pattern)

SDXL Translator 应产出:
```
<quality_stack>, <character_trigger>, <modifications>, <expression>, ...
```

其中 `<modifications>` 放在 `<character_trigger>` 之后，保证 LoRA 先生效再改造。

## 3. 负向基线 (Negative Baseline)

```
multiple characters, wrong character, different person
```

## 4. 推荐参数

- LoRA strength: 0.8（默认起点）
- CFG: 5.5 - 7.0
- Sampler: DPM++ 2M Karras
- Steps: 28 - 35

## 5. 反模式 (Anti-Patterns)

- ❌ 同时填 `anchored_identity` 和 `appearance`（冲突）
- ❌ LoRA strength > 1.0（会破坏模型基础能力）
- ❌ 在 negative 里放角色名（会导致负向生效）

## 6. 示范配方 (Verified Recipes)

### 配方 A · 雷电将军二创

**场景**: 雷电将军穿女仆装，商业立绘级

**Checkpoint**: ponyDiffusionV6XL.safetensors
**LoRA**: raiden_shogun_v2.safetensors (strength: 0.8)

**正向提示词**:
```
score_9, score_8_up, score_7_up, 1girl, raiden shogun \(genshin impact\),
maid dress, maid apron, dignified, closed mouth, full body, standing,
indoor mansion, golden hour, volumetric lighting, thick coating,
masterpiece, best quality
```

**负向提示词**:
```
score_6, score_5, score_4, lowres, bad anatomy, bad hands,
multiple characters, wrong character, different person
```

**参数**:
- Steps: 30
- CFG: 6.5
- Sampler: DPM++ 2M Karras
- Size: 832x1216

**验证结果**: ✅ 出图质量 85 分，角色一致性 95%
```

### 2.2 YAML Front-matter 字段说明

| 字段 | 类型 | 必填 | 说明 |
|------|------|------|------|
| `skill_id` | string | ✅ | 唯一标识符，snake_case 命名 |
| `skill_type` | enum | ✅ | `core` / `methodology` / `medium` / `community` |
| `compatible_families` | array | ✅ | 兼容的模型家族: `sdxl` / `pony` / `illustrious` / `flux` |
| `priority` | float | ✅ | 冲突时优先级（0-1），越高越优先 |
| `activate_when` | array | ✅ | 激活条件表达式（SkillRouter 读取） |
| `verified_by_user` | boolean | ✅ | 是否经过画师验证 |
| `author` | string | ✅ | 作者标识 |
| `version` | string | ✅ | 版本号（语义化版本） |

### 2.3 activate_when 条件表达式

支持的表达式类型:

```yaml
activate_when:
  - character.anchor_mode == "lora_anchored"           # 字段相等
  - style.quality_tier in ["high", "masterpiece"]      # 字段包含
  - style.art_family == "anime"                        # 字段匹配
  - asset_pack.loras.length > 0                        # 数组长度
```

### 2.4 Markdown 正文结构建议

推荐包含以下章节（非强制）:

1. **核心规则 (Core Rules)** - 最重要的原则，LLM 必须遵守
2. **Prompt 模式 (Prompt Pattern)** - 提示词结构模板
3. **负向基线 (Negative Baseline)** - 推荐的负向提示词
4. **推荐参数** - CFG / Sampler / Steps 等
5. **反模式 (Anti-Patterns)** - 常见错误和禁忌
6. **示范配方 (Verified Recipes)** - 至少 1 个完整的可复现配方

---

## 三、贡献流程

### 3.1 官方 Skill (core / methodology / medium)

**贡献者**: 项目维护者 + 核心画师贡献者

**流程**:
1. 在 `skills/core/` 或对应目录创建 `.md` 文件
2. 按格式规范编写内容
3. 至少包含 1 个在真实 ComfyUI 环境验证通过的示范配方
4. 提交 PR，标题格式: `[Skill] Add <skill_id>`
5. Review 通过后合并

### 3.2 社区 Skill (community)

**贡献者**: 任何画师

**流程**:
1. 在 `skills/community/` 创建 `.md` 文件
2. `skill_type` 必须为 `community`
3. `author` 填写你的 GitHub 用户名或画师名
4. `verified_by_user` 必须为 `true`（表示你自己验证过）
5. 提交 PR，标题格式: `[Community Skill] Add <skill_id>`
6. 简单 Review 后合并（不要求严格验证）

### 3.3 Skill 命名规范

- 文件名: `snake_case.md`，例如 `character_anchored_with_lora.md`
- skill_id: 与文件名一致（不含 `.md`）
- 中英文双语标题: `English Title · 中文标题`

---

## 四、Skill 使用示例

### 4.1 SkillRouter 自动激活

```python
# backend/app/services/ai/copilot_v2/skill_router.py

activated_skills = SkillRouter.select(intent)
# 返回: [character_anchored_with_lora, pony_family_base, commercial_illustration_quality]
```

### 4.2 IntentExpander 注入

```python
# backend/app/services/ai/copilot_v2/expander.py

skill_briefing = build_skill_briefing(activated_skills)
# skill_briefing 包含 3 个 Skill 的完整 Markdown 内容

system_prompt = PromptLoader.load_prompt('intent_parser_skill', {
    'skill_hints_briefing': skill_briefing,
    ...
})
```

### 4.3 PromptTranslator 应用

```python
# backend/app/services/ai/copilot_v2/translator/sdxl_translator.py

quality_stack = build_quality_stack(activated_skills)
# 从 pony_family_base Skill 提取: ["score_9", "score_8_up", "score_7_up"]

negative_baseline = build_negative_baseline(activated_skills)
# 从 character_anchored_with_lora Skill 提取: ["multiple characters", "wrong character"]
```

---

## 五、FAQ

### Q1: Skill 会不会导致 prompt 过长？

A: SkillRouter 有硬上限（最多 5 个 Skill），并按 priority 排序。超过上限的低优先级 Skill 会被截断。

### Q2: 两个 Skill 推荐矛盾参数怎么办？

A: 按 priority 排序，高优先级 Skill 的参数覆盖低优先级。未来会引入 Skill 冲突检测机制。

### Q3: 如何更新已有 Skill？

A: 修改 `.md` 文件，bump `version` 字段，提交 PR。旧版本 Skill 会被自动替换。

### Q4: Skill 可以调用其他 Skill 吗？

A: v1.0 不支持。v2.0 计划引入 Skill 依赖机制（`depends_on` 字段）。

### Q5: 如何测试 Skill 是否生效？

A: 
1. 在 IntentExpander 日志中查看 `activated_skills` 列表
2. 在 PromptTranslator 输出中查看是否包含 Skill 的质量栈/负向基线
3. 最终出图质量是否符合 Skill 描述的效果

---

## 六、当前 Skill 清单

### Core (5 个)

- [x] `character_anchored_with_lora.md` - 角色 LoRA 锚定原则
- [x] `commercial_illustration_quality.md` - 商业立绘质量栈（Pony/Illustrious/SDXL 三派对照）
- [x] `pony_family_base.md` - Pony 派 score_X 体系
- [x] `sdxl_family_base.md` - 原生 SDXL 派质量栈
- [x] `flux_family_base.md` - Flux 派自然语言提示词习惯

### Methodology (0 个)

暂无，等待画师贡献。

### Medium (0 个)

暂无，等待画师贡献。

### Community (0 个)

欢迎画师贡献你的独门配方！

---

**文档版本**: v1.0  
**最后更新**: 2026-04-18  
**维护者**: L-Port 项目组
