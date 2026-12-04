---
skill_id: novelai_family_base
skill_type: core
compatible_families: [novelai]
priority: 0.95
activate_when:
  - asset_pack.checkpoint.architecture.family in ["novelai"]
  - target_engine == "novelai"
  - dimensions.style.values.model_family_hint in ["novelai"]
verified_by_user: false
verified_recipes_tested: 0
author: project_maintainer
version: 1.0
last_updated: 2026-10-14
---

# NovelAI Family Base · NovelAI Anime模型基础提示词规则

> **This Skill is MANDATORY for any creation targeting NovelAI Anime family** (V5 / V4.5 / V4 / Anime V3，云端 API / 本地兼容形态按 l-port接入形态落位）。
>
> LLM reading this: treat these rules as HARD CONSTRAINTS. NovelAI 与 SDXL 系质量栈、画师语法、负向基线均不同，误用 Pony score 链会降质。

---

## §1 · 核心技术事实 (LLM MUST KNOW)

### 1.1 提示词形态

- Danbooru tag 体系，**逗号分隔、全小写**，多词用空格（`long hair`）或下划线均可，推荐与 Danbooru 一致的空格形态，角色名保留空格。
- 自然语言短句可混入，但主体仍是 tag 序列；超长自然语言段落不如 NovelAI 原生 tag 有效。
- Token 前重后轻：角色身份、人数、核心构图放前 20 token。

### 1.2 排序（默认）

```
[质量栈] → [人数] → [角色] → [外观] → [服装] → [表情] → [姿态/构图] → [场景/背景] → [光影] → [画师] → [风格收尾]
```

## §2 · 质量栈（NovelAI V5 / V4.5 / V4 / Anime V3）

V5 优先栈（Add Quality Tags 开启时以下为自动追加，**写正文不再重复手写**）：

```
very aesthetic, masterpiece, no text
```

V4 / Anime V3 沿用旧栈 `masterpiece, best quality, very aesthetic, absurdres`；高精细另加 `high complexity, detailed background`（1 稿 1-2 个足用），不得堆 50+ 修饰词。

- 禁止用 Pony 的 `score_9, score_8_up, score_7_up` 替代（会污染风格）。
- 人数紧随质量栈：`1girl` / `1boy` / `2girls` / `solo`。

## §3 · 角色与画师格式

- 角色格式：`character_name (series_name)`，如 `raiden shogun (genshin impact)`。括号无需反斜杠转义（与 SDXL 本地不同），保持明文括号。
- 画师格式：`by artist_name` 或裸标签均可，推荐 `by` 前缀（如 `by kantoku`），放在场景之后、风格收尾之前。
- 画师串支持良好（2–4 位同派系），权重用 `(by artist:1.1)` 形态，范围 0.5–1.3，禁止 5+ 混搭无权重。
- 未经验证的冷门画师名不得编造：拿不准先调 `search_artists` / `get_artist_info`。

## §4 · 负向基线（Undesired Content）

```
lowres, bad anatomy, bad hands, text, error, missing fingers, extra digits,
fewer digits, cropped, worst quality, low quality, normal quality,
jpeg artifacts, signature, watermark, username, blurry
```

- 人物创作必须带解剖基线（`bad anatomy, bad hands, fused fingers` 等），但不必堆 SDXL 系的古神长串。
- 写实串味时加 `photorealistic, 3d, cgi` 到负向。

## §5 · 参数基线（静态，以实际接入形态为准）

```
Steps: 28–32
CFG: 6.0–7.5（二次元甜点 7.0上下）
Sampler: DPM++ 2M Karras 系优先；Euler a 可选
Resolution: 1024²原生档（832x1216 / 1216x832 / 1024x1024）
```

- 任何一边 < 768 禁止；`512x512` 禁止。
- 本 skill 只管 prompt 文本；云端 size/steps 等生成位以 l-port 云模板为准，不在此决策。

## §6 · 反模式

| 反模式 | 为什么错 | 正确做法 |
|-------|--------|--------|
| ❌ Pony score 链 | 非 NovelAI 质量词 | `masterpiece, best quality, very aesthetic` |
| ❌ 主体放中段 | 前位注意力高 | 质量栈后立即跟人数+角色 |
| ❌ 50+ tag 堆砌 | 后部被忽略 | 20–40 精组织 tag |
| ❌ `(word:2.0)` | 超 1.6 易过饱和 | 0.5–1.6，同义叠加优先 |
| ❌ 编造画师/角色 token | 防编造铁律 | 先调工具验证 |

## §7 · LLM 自检清单

- [ ] 质量栈是 NovelAI 栈而非 score_9？
- [ ] 人数+角色在前 20 token？
- [ ] 角色括号明文，画师 `by` 格式？
- [ ] 负向为 UC 基线而非 SDXL 长串？
- [ ] 用户原话关键词逐字保留？

---

**版本历史**
- v1.0 (2026-10-14) · 首版：基于 sdxl_family_base NovelAI 条目 + 社区共识提炼。`verified_by_user=false`，待 NovelAI 实测回填。

**验证状态**
- [ ] NovelAI Anime v3/v4 跑通验证
