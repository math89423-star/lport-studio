---
skill_id: flux_family_base
skill_type: core
compatible_families: [flux]
priority: 0.95
activate_when:
  - asset_pack.checkpoint.architecture.family in ["flux"]
  - target_engine == "comfyui_flux"
  - dimensions.style.values.model_family_hint in ["flux"]
verified_by_user: false
verified_recipes_tested: 0
author: project_maintainer
version: 1.0
last_updated: 2026-10-14
---

# Flux Family Base · Flux系模型基础提示词规则

> **This Skill is MANDATORY for any creation targeting Flux.1 family** (Flux.1 Dev / Schnell + Anime LoRA like AniFlux / MJanime).
>
> LLM reading this: treat these rules as HARD CONSTRAINTS, not suggestions. Flux is NOT SDXL. SDXL tag habits break Flux images.

---

## §1 · 核心技术事实 (LLM MUST KNOW)

### 1.1 架构差异

- Flux.1 是 Flow Matching + 蒸馏架构，12B 参数，**非 SDXL**，无 CLIP Skip 概念。
- 文本编码器为 T5 + CLIP 双编码器，偏好**连贯自然语言**，对 Danbooru tag 堆砌不敏感。
- 二次元必须挂 Anime LoRA（如 AniFlux、MJanime），LoRA 权重 0.5–1.3（强风格 1.0，轻风格 0.5–0.6）。

### 1.2 提示词形态

- **自然语言段落为主**，2–5 句完整英文句子，非逗号 tag 列表。
- 推荐起头：`This is a digital highly detailed anime-style illustration of ...`
- 之后按“主体 → 场景 → 光影 → 氛围 → 镜头”展开，每句一个画面要素。
- 禁止：`score_9` / `masterpiece, best quality` 开头、Danbooru 下划线堆砌、`BREAK`、`(word:1.3)` 权重语法（Flux 基本忽略）。

### 1.3 CFG 铁律（本地 ComfyUI）

```
KSampler CFG 必须 = 1.0（硬性）
用 FluxGuidance 节点替代，值 2.0–4.0（二次元甜点 3.5）
无 FluxGuidance 节点 → 建议更换工作流
```

- 用 SDXL 的 CFG 7.0 会严重过饱和（Deep Fried）。
- Schnell（蒸馏版）：4–8 steps，CFG 1.0；Dev：20–30 steps，Guidance 3.5。

---

## §2 · Prompt 结构模板

```
This is a digital highly detailed anime-style illustration of [主体 + 外观 + 服装 + 姿态].
[场景描述 1–2 句，含环境 + 道具 + 空间关系].
[光影描述 1 句，含光源 + 方向 + 色温].
[氛围 + 镜头 1 句].
```

**示范**：

```
This is a digital highly detailed anime-style illustration of a girl with long silver
hair wearing a white dress standing in a moonlit garden. Fireflies drift around
ancient stone lanterns while petals fall through the night air. Soft blue ambient
lighting with gentle rim light on her hair, magical serene atmosphere, wide cinematic
composition with detailed background.
```

---

## §3 · 质量与负向

- 正向不加 SDXL 质量栈；用自然语言质量描述：`highly detailed, clean linework, polished finish`。
- 负向：Flux 原生对负向支持弱。如需排他，用行内排除句 `without photorealistic skin texture, without 3d render look`，而非 SDXL 负向长串。
- 二次元保护：确有写实串味时才加 `photorealistic, 3d render` 到负向。

---

## §4 · 参数基线（静态，动态以 params_skill 为准）

```
Sampler: Euler
Scheduler: Simple（或 Beta）
Steps: 25–30（Dev），8–16（Fast/Schnell）
CFG: KSampler 1.0 + FluxGuidance 3.5
Resolution: 1024x1024 或等比（1024²原生）
VAE: Flux 内置 16ch Ae，不兼容 sdxl_vae
LoRA: Anime LoRA 0.5–1.3
```

---

## §5 · 反模式

| 反模式 | 为什么错 | 正确做法 |
|-------|--------|--------|
| ❌ `score_9, source_anime, 1girl, ...` | Flux 不吃 score 体系 | 自然语言段落 |
| ❌ CFG 7.0 | 过饱和烧焦 | CFG 1.0 + Guidance 3.5 |
| ❌ 50+ tag 堆砌 | 后部被忽略 | 3–5 句有效描述 |
| ❌ `(word:1.5)` / `BREAK` | Flux 忽略或误读 | 行内强调（同义展开） |
| ❌ sdxl_vae | 不兼容 | Flux 内置 VAE |

---

## §6 · 用户原话优先级

- 用户原话中的主体/场景/氛围描述必须保留并翻译为自然语言句子，不得改写为 tag。
- 用户若给了 tag（如 `bokeh`），转写为句子成分（`with soft bokeh in the background`），而不是裸 tag。

---

## §7 · LLM 自检清单

- [ ] 起头是自然语言句而非质量 tag？
- [ ] CFG 按 1.0 + Guidance 处理？
- [ ] 无 score_/masterpiece 开头、无 BREAK、无权重语法？
- [ ] LoRA 需求是否声明（二次元必须）？
- [ ] 负向是否精简（行内排除优先）？

---

**版本历史**
- v1.0 (2026-10-14) · 首版：补齐 router 引用的缺失文件，基于 diffusion_guide Flux 节 + craft_guide Flux 节提炼。待真实 ComfyUI 验证。

**验证状态**
- [ ] Flux Dev + AniFlux 跑通验证
