---
skill_id: anima_family_base
skill_type: core
compatible_families: [anima]
priority: 0.95
activate_when:
  - asset_pack.checkpoint.architecture.family in ["anima"]
  - target_engine == "comfyui_anima"
  - dimensions.style.values.model_family_hint in ["anima"]
verified_by_user: false
verified_recipes_tested: 0
author: project_maintainer
version: 1.0
last_updated: 2026-10-14
---

# Anima Family Base · Anima族模型基础提示词规则

> **This Skill is MANDATORY for any creation targeting Anima family** (Anima / SilverMoonMix / Anima Evolved, Qwen3 text encoder, non-SDXL).
>
> LLM reading this: treat these rules as HARD CONSTRAINTS. SDXL tag habits (underscore stacking, masterpiece-only, heavy negatives) produce broken or off-character Anima images.

---

## §1 · 核心技术事实 (LLM MUST KNOW)

### 1.1 架构

- Anima 基于 NVIDIA Cosmos，约 2B 参数，**非 SDXL 架构**，文本编码器为 Qwen3（因果注意力），无 CLIP Skip 概念。
- VAE 专属 `qwen_image_vae.safetensors`，不兼容 `sdxl_vae`。
- 纯二次元，不做写实。

### 1.2 提示词形态（官方顺序，严禁调序）

```
[质量词] [人数] [角色token] [外观绑定句(必须紧跟角色!!!)] [系列token] @[画师anima_token] [自然语言≥2句]
```

**示范**：

```
masterpiece, best quality, score_7, safe, 1girl, the herta (honkai: star rail),
long brown hair, purple eyes, large black hat, black and purple dress,
honkai: star rail, @kantoku,
A girl with long brown hair stands in a grand library hall, soft golden light
streaming through tall windows, dust motes floating in the air, cinematic composition.
```

### 1.3 四条铁律

1. **画师必须 `@` 前缀**（如 `@kantoku`）。不加则风格权重极低。`@` 仅用于画师，角色/系列/标签前禁止加 `@`。
2. **角色 token 后必须紧跟外观绑定句**（`appearance_binding_sentence` 或 `minimal_anchor_tags`）。Anima 仅靠角色名无法稳定锁定外观，缺绑定 = 输出不像该角色。
3. **小写空格分隔，非下划线**（`long brown hair` 而非 `long_brown_hair`）。角色/系列 token 形如 `the herta (honkai: star rail)`。
4. **自然语言至少 2 句**。短 prompt 出意外结果；长描述给出场景 + 光影因果。

---

## §2 · 质量栈与分级

```
masterpiece, best quality, score_7, safe
```

- 分级标签：`safe` / `sensitive`（按任务档位选一，始终保持在公开安全范围）。
- 人数标签紧随其后：`1girl` / `1boy` / `2girls` / `solo`。
- 质量词放开头，禁止放末尾（与 Animagine 相反）。

---

## §3 · 角色锚定

- 角色 token 唯一合法来源：`lookup_character` 返回的 `anima_character_token`。
- 系列 token 来源：`franchise_token`（如 `honkai: star rail`）。
- 外观绑定来源：`appearance_binding_sentence` 优先，其次 `minimal_anchor_tags`，最后才用自行组织的外观句。
- 换装/换背景时：**角色 token + 外观绑定句不动**，只动服装层或场景层。

---

## §4 · 画师格式

- 画师 token 唯一合法来源：`get_artist_info` / `search_artists` 返回的 `anima_token`（已带 `@`）。
- 禁止用 `danbooru_tag` 替代 `anima_token`。
- 位置：系列 token 之后、自然语言之前。
- 多画师混搭不稳定（Qwen3 因果注意力导致 token 向量偏移）。默认单画师；确需混搭必须在 reasoning 中声明风险。

---

## §5 · 权重与负向

- 权重语法 `(word:2.0)` 有效，但需要比 SDXL 更高值（**2.0–3.0** 才可见效）。SDXL 的 1.1–1.3 在 Anima 上几乎无感。
- 权重禁区：禁止嵌套权重；单权重不超过 3.0。
- 负向词：**不加或极少**。官方基线仅 `worst quality, low quality, score_1, score_2, score_3, artist name` 量级。加错负向会破坏画师风格。
- 人物创作仍建议保留最小解剖基线，但须精简（`bad anatomy, bad hands` 级别即可），不得堆 SDXL 长串。

---

## §6 · 参数基线（静态，动态以 params_skill 为准）

```
Sampler: er_sde（官方默认），备选 euler_a / uni_pc + ddim_uniform
Scheduler: 默认；油画感可用 beta57
Steps: 30–50（官方），社区甜点 25–35
CFG: 4–6（base），4–5（SilverMoonMix）；支持 CFG++ (<2)
Resolution: 1024² ±30%，上限约 1536²；甜点 ~1MP（1024x1024 / 896x1152）
VAE: qwen_image_vae（专属）
Hires: 单次上限约 1.5x；高分辨率建议两次（1.5x → 指定目标）
```

---

## §7 · 反模式

| 反模式 | 为什么错 | 正确做法 |
|-------|--------|--------|
| ❌ 角色 token 前加 `@` | `@` 是画师开关 | 角色裸 token，画师才 `@` |
| ❌ 角色后无外观绑定 | Anima 锁不住角色 | 紧跟绑定句 |
| ❌ 下划线 tag 堆砌 | Anima 用空格 | 小写空格 |
| ❌ 无自然语言 / 只有 1 句 | 短 prompt 意外结果 | ≥2 句场景 + 光影 |
| ❌ SDXL 长负向串 | 破坏画师风格 | 不加或极少 |
| ❌ `(word:1.2)` 微调 | Anima 无感 | 2.0–3.0 或同义展开 |
| ❌ sdxl_vae | 不兼容 | qwen_image_vae |

---

## §8 · LLM 自检清单

- [ ] 顺序是质量 → 人数 → 角色 → 外观绑定 → 系列 → @画师 → ≥2句NL？
- [ ] 角色 token 来自 lookup_character，画师 token 来自 get_artist_info？
- [ ] 角色前无 `@`，画师有 `@`？
- [ ] 小写空格，无下划线堆砌？
- [ ] 负向极简，权重如用则 ≥2.0？
- [ ] reasoning 是否说明画师选择与绑定来源？

---

**版本历史**
- v1.0 (2026-10-14) · 首版：基于 craft_guide Anima 节 + diffusion_guide Anima 节 + creative/pipeline_chat_system Anima 铁律提炼。待真实 ComfyUI 验证。

**验证状态**
- [ ] Anima base + SilverMoonMix 跑通验证
