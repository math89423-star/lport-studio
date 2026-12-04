---
skill_id: sdxl_family_base
skill_type: core
compatible_families: [sdxl, pony, illustrious, animagine, noobai]
priority: 0.95
activate_when:
  - asset_pack.checkpoint.architecture.family in ["sdxl", "pony", "illustrious", "animagine", "noobai"]
  - target_engine == "comfyui_sdxl"
  - dimensions.style.values.model_family_hint in ["sdxl", "pony", "illustrious"]
verified_by_user: false
verified_recipes_tested: 0
author: project_maintainer
version: 1.1
last_updated: 2026-04-18
---

# SDXL Family Base · SDXL 系模型基础提示词规则

> **This Skill is MANDATORY for any creation targeting SDXL-family models** (base SDXL, Pony Diffusion, Illustrious XL, Animagine XL, NoobAI, and their fine-tunes).
>
> LLM reading this: treat these rules as HARD CONSTRAINTS, not suggestions. Violating them produces broken images.

---

## §1 · 核心技术事实 (LLM MUST KNOW)

### 1.1 双文本编码器架构

SDXL 使用**两个文本编码器同时工作**:
- **CLIP ViT-L** (小) — 擅长处理**具体的、标签化的 tag 列表**
- **OpenCLIP ViT-bigG** (大) — 擅长处理**抽象的、连贯的自然语言短句**

**实战意义**: 一个高质量的 SDXL prompt 必须**同时满足两个编码器**。
- 纯 tag 堆砌 → G 编码器吃亏 → 风格把握不准
- 纯自然语言 → L 编码器吃亏 → 细节丢失

**推荐结构**:
```
<quality tags>, <booru tags for specifics>, <a brief natural-language phrase for overall mood>
```

### 1.2 Token 窗口与前后权重

- 每段文本按 **75 token 为一个 chunk** 切分
- **排在前面的 token 权重更高**,排在 chunk 末尾的 token 容易被稀释
- 超过 75 token 会自动开新 chunk,但**跨 chunk 的语义关联会减弱**

**实战意义**:
- **把"最重要的概念放前 20 个 token"**
- 角色触发词、主体身份、核心构图属性必须在最前
- 背景细节、次要修饰可放后面
- 用 `BREAK` 关键字显式切分 chunk,避免语义漂移 (见 §4.5)

### 1.3 权重语法(标准 AUTOMATIC1111 / ComfyUI 语法)

| 语法 | 效果 | 等价关系 |
|------|------|--------|
| `(token)` | ×1.1 emphasis | = `(token:1.1)` |
| `((token))` | ×1.21 | = `(token:1.21)` |
| `[token]` | ÷1.1 de-emphasis | ≈ `(token:0.91)` |
| `(token:1.3)` | 数值权重 | 精确控制 |
| `(token:0.7)` | 数值权重 < 1 | 减弱 |
| `\(token\)` | 字面括号 | 用于转义,如角色名里的 `\(genshin impact\)` |

**权重合法范围**: **0.5 ~ 1.6**
- 超过 1.6 会产生 "塑料化 / 过饱和 / 伪影"
- 低于 0.5 几乎等于去掉这个 token
- 新手常犯错: `((((word))))` (×1.46) 已经接近上限了,**叠 5 层以上几乎必然翻车**

**嵌套权重相乘陷阱**:
```
((a dog:1.5) with a bone:1.5)
           ↓ 内层 "a dog" 实际权重
= (a dog : 1.5 × 1.5 × 1.5) = 3.375  ← 远超 1.6 上限!
```

**LLM 必须避免的反模式**: 嵌套权重包括数值权重的结构。如果确实需要两层强调,显式写 `(a dog:2.0)` 而非嵌套。

### 1.4 分辨率铁律

**SDXL 的原生训练分辨率**:
- `1024 × 1024` (正方形)
- `832 × 1216` (人像竖)
- `1216 × 832` (横幅)
- `768 × 1344` / `1344 × 768` (更极端比例)

**绝对禁止**:
- ❌ `512 × 512` — SDXL 在此分辨率下质量极差,会出现"模糊崩坏"
- ❌ 任何一边小于 768 的尺寸

---

## §2 · 黄金排序法则(七要素在 SDXL 语境下的标准顺序)

### 2.1 默认排序(基线配方)

这是**无偏好倾向**下的默认顺序,LLM 在用户没有明确侧重点时遵循此顺序:

```
┌─────────────────────────────────────────────────────┐
│ [1] 质量栈         masterpiece, best quality, ...   │
│ [2] 人物数量       1girl, solo / 2girls / ...       │
│ [3] 角色标识       raiden shogun \(genshin impact\) │
│ [4] 角色特征       long hair, purple eyes, ...      │
│ [5] 服装           maid dress, maid apron, ...      │
│ [6] 表情           calm expression, closed mouth    │
│ [7] 姿势 / 构图    full body, standing, ...         │
│ [8] 场景 / 背景    indoor, mansion, window          │
│ [9] 光影           warm lighting, window light      │
│ [10] 风格 / 画风    anime style, thick coating      │
└─────────────────────────────────────────────────────┘
```

**为什么是这个顺序**: 前位的 token 得到最大注意力,**角色身份和数量必须最先被模型理解**,否则背景再美也是"对不上的角色"。

### 2.2 意图驱动的动态调整(LLM 核心技能)

**这是 LLM 在 IntentExpander 阶段最需要学会的事情** —— 根据用户意图的**侧重点**,动态调整要素排序,把用户真正想强调的维度提前。

#### 场景 A · 用户强调"梦幻/奇幻背景"

触发关键词: "梦幻", "奇幻", "宏大场景", "氛围感", "dreamy", "fantasy landscape"

```
[1] 质量栈
[2] 画风氛围 ← 提前: dreamy atmosphere, fantasy art
[3] 场景 ← 提前: enchanted forest, floating islands, ethereal
[4] 光影 ← 提前: volumetric light, god rays, magical particles
[5] 人物数量 + 角色
[6] 其他...
```

**示范**:
```
masterpiece, best quality,
dreamy atmosphere, ethereal fantasy,
enchanted forest, floating islands, glowing mushrooms, (mystical fog:1.2),
volumetric light, god rays through canopy, magical particles,
1girl, solo, raiden shogun \(genshin impact\),
long purple hair, looking at viewer,
standing, full body, flowing dress
```

#### 场景 B · 用户强调"光影表现"

触发关键词: "强调光影", "戏剧化光线", "dramatic lighting", "电影感光影"

```
[1] 质量栈
[2] 光影 ← 提前并加权: (dramatic lighting:1.3), chiaroscuro
[3] 光源 ← 明确: (rim light from behind:1.2), backlighting
[4] 人物数量 + 角色
[5] 姿势 ← 适配光源的姿态
[6] 其他...
```

**示范**:
```
masterpiece, best quality,
(dramatic lighting:1.3), chiaroscuro, cinematic lighting,
(rim light from behind:1.2), backlighting, volumetric fog,
strong shadows on face, warm highlights cool shadows,
1girl, solo, raiden shogun,
looking away, pensive expression,
three-quarter view, half shadow on face,
dark indoor temple, moonlight through window
```

#### 场景 C · 用户强调"人物姿态/动作"

触发关键词: 详细姿态描述,如"挥剑", "侧身回眸", "蜷缩", "跳跃"

```
[1] 质量栈
[2] 人物数量
[3] 角色
[4] 姿势 + 动作 ← 提前并加细节: (dynamic pose:1.2), mid-swing, motion blur
[5] 构图匹配姿态: low angle, action shot
[6] 其他...
```

**示范**:
```
masterpiece, best quality,
1girl, solo, raiden shogun,
(dynamic action pose:1.3), (wielding katana:1.2), mid-swing, motion blur,
feet off ground, hair flying, armor clashing,
low angle shot, dutch angle, action shot,
purple lightning effects, dark stormy sky background,
anime style, detailed shading
```

#### 场景 D · 用户强调"服装/角色设计细节"

触发关键词: 详细服装描述,如"华丽刺绣", "多层裙摆", "特定配饰"

```
[1] 质量栈
[2] 人物数量
[3] 角色
[4] 服装 ← 提前并大幅展开: (elaborate embroidery:1.2), multiple layers, silk details
[5] 配饰 ← 明确: gold accessories, ornate hairpin
[6] 其他...
```

#### 场景 E · 用户强调"情绪/氛围"

触发关键词: "忧郁", "温馨", "孤独", "宁静"

```
[1] 质量栈
[2] 情绪词 ← 提前: (melancholic atmosphere:1.2), somber mood
[3] 表情 ← 匹配情绪: (sad expression:1.1), tears in eyes, downcast eyes
[4] 光影 ← 匹配情绪: cool tones, soft diffused light
[5] 其他...
```

### 2.3 排序调整的元规则

**LLM 在决定排序时遵循三条元规则**:

1. **用户明确说的"我想强调 X"** → X 类维度全部提前到紧跟质量栈之后
2. **用户描述某维度细节远多于其他维度** → 该维度自动视为侧重点,提前
3. **用户只给了简陋意图(如"画雷电将军")** → 走 §2.1 默认排序

**绝对不要做的事**:
- ❌ 把 "角色" 放到背景/氛围之后(除非用户明确说"画一个以场景为主的画面,人物只是点缀")
- ❌ 把质量栈放到 prompt 中段或末尾
- ❌ 无论用户侧重什么,都坚持一成不变的顺序

---

## §3 · 质量栈与模型家族(必须区分)

### 3.1 基础 SDXL 1.0 (Stability AI 官方)

```
masterpiece, best quality, high resolution, absurdres
```

### 3.2 Pony Diffusion V6 / Pony 派

**Pony 使用独特的 score 系统,不是 masterpiece**:
```
score_9, score_8_up, score_7_up, score_6_up,
source_anime, (避免 source_pony, source_furry 除非确实要这些风格)
```

**负向专用**:
```
score_4, score_5, score_6, source_furry, source_pony
```

### 3.3 Illustrious XL / NoobAI 派

```
masterpiece, best quality, high resolution, absurdres
```

与原生 SDXL 接近,但对 Danbooru tags 兼容性更好。

### 3.4 Animagine XL

```
masterpiece, best quality, very aesthetic, absurdres
```

**必须以 `1girl` / `1boy` 紧随其后**,这是 Animagine 的训练习惯。

### 3.5 NovelAI Anime v3 (如有 API)

```
masterpiece, best quality, very aesthetic, absurdres
```

### 3.6 LLM 的决策规则

**根据 AssetPack.checkpoint.architecture.family 选择质量栈**:

```
if family == "pony":
    quality_stack = "score_9, score_8_up, score_7_up"
elif family in ["illustrious", "noobai"]:
    quality_stack = "masterpiece, best quality, absurdres"
elif family == "animagine":
    quality_stack = "masterpiece, best quality, 1girl, "  # 触发器
elif family == "sdxl":
    quality_stack = "masterpiece, best quality, high resolution"
else:
    # 未知 SDXL 变体 - 使用最保守的通用质量栈
    quality_stack = "masterpiece, best quality"
```

**绝对禁止**:
- ❌ 给 Pony 模型用 `masterpiece` 而不用 `score_9` — 会大幅降低质量
- ❌ 给非 Pony 模型用 `score_9_up` — 会污染风格

---

## §4 · Booru Tag 语法规范

### 4.1 基础语法

- **逗号分隔**: `long_hair, blue_eyes, school_uniform`
- **多词用下划线**: `long_hair`(不是 `long hair`),`school_uniform`(不是 `school uniform`)
- **数量用数字前缀**: `1girl, 2boys, 3girls`
- **例外**: 自然语言短语**可以**用空格(例: "in a magical forest")但要和 tag 区隔

### 4.2 角色名的标准格式

**Danbooru 标准**: `character_name \(source\)`

正确示例:
```
raiden shogun \(genshin impact\)
hu tao \(genshin impact\)
frieren
saber \(fate\)
```

**注意**:
- 括号**必须**用反斜杠转义 `\(` `\)`,否则 SDXL 会把它当成权重
- 角色名本身用**空格**(不是下划线),这是 Danbooru 的命名习惯

### 4.3 推荐 tag 数量

**SDXL 最佳响应: 20 - 40 个组织良好的 tag**

- 少于 15 个 → 模型想象空间过大,细节失控
- 多于 50 个 → 后面的 tag 基本被忽略,浪费

### 4.4 tag 与自然语言混用

**推荐策略**:
```
<质量 tags> , <booru tags for character/outfit/pose> , <brief natural-language for overall mood>
```

**示范**:
```
masterpiece, best quality,
1girl, solo, raiden shogun \(genshin impact\), maid dress, full body, standing,
an elegant portrait with a serene atmosphere, warm afternoon sunlight
```

这样既满足了 L 编码器(tag 结构),又满足了 G 编码器(自然语言)。

### 4.5 BREAK 关键字用法(必须严格遵守)

`BREAK` (必须大写,独立成词,前后必须有空格或换行) 强制开始新的 75-token chunk。

#### 4.5.1 BREAK 的正确使用场景

**BREAK 是用来隔离"语义无关的不同区块"的,不是用来分行的。**

✅ **正确场景 A · 隔离人物与场景**:
```
masterpiece, best quality, 1girl, solo, raiden shogun, purple hair, purple eyes
BREAK
indoor mansion, large windows, golden hour sunlight, ornate furniture
BREAK
warm color palette, cinematic composition, anime style
```

**为什么**: 人物特征 (`purple hair`) 和场景 (`window`) 在不同的 chunk,防止模型把"紫色"属性串到窗户上。

✅ **正确场景 B · 隔离多角色各自属性**:
```
2girls,
1girl, long hair, red dress, on the left
BREAK
1other girl, short hair, blue dress, on the right
```

**为什么**: 防止模型混淆 "long hair" 和 "blue dress" 的归属。这也是 Regional Prompter 等插件的核心用法。

✅ **正确场景 C · 长 prompt 分块管理**:
当 prompt 超过 60 token 时,在**自然语义切换点**插入 BREAK。

#### 4.5.2 BREAK 的反模式(绝对禁止)

❌ **反模式 1 · 在同一维度内部切断**:

```
# 致命错误
1girl, shopping cart BREAK stuffed, sweets, wing hair accessory
```

**为什么错**: `shopping cart`、`stuffed`、`sweets`、`wing hair accessory` 都是**同一个角色的物品/配饰**,属于同一语义单元。BREAK 会把它们拆散到两个独立 chunk,模型会**失去它们之间的关联**,可能导致:
- `stuffed` 脱离上下文被误解
- `wing hair accessory` 和 `shopping cart` 不再被视为同一场景的元素
- 物品属性错乱地粘到其他 tag 上

**正确做法**:
```
1girl, shopping cart, stuffed toys in the cart, sweets, wing hair accessory
```
全部保留在同一 chunk,让模型理解它们的归属关系。

❌ **反模式 2 · 过度使用 BREAK**:

```
# 过度使用
1girl BREAK solo BREAK long hair BREAK blue eyes BREAK school uniform BREAK...
```

**为什么错**: 频繁的 BREAK 打断了 token 之间的注意力流动,模型会失去整体感。

❌ **反模式 3 · 短 prompt 使用 BREAK**:

**< 50 token 的 prompt 不需要 BREAK**。本身就在单个 chunk 内,加 BREAK 纯属多余。

❌ **反模式 4 · 用 break (小写)**:

```
# 错误语法
1girl, solo, break indoor, window  ← break 小写,不会被识别
```

BREAK **必须全大写**,这是 AUTOMATIC1111 / ComfyUI 的语法规定。小写 `break` 会被当成普通 token,反而污染 prompt。

#### 4.5.3 BREAK 使用决策树 (LLM MUST FOLLOW)

```
prompt 总 token 数 < 50?
    │
    ├─ YES → 不用 BREAK
    │
    └─ NO → 存在明显的语义边界吗?
                │
                ├─ "人物 → 场景" 转换点 → 在转换点加 BREAK
                │
                ├─ "多角色切换" 转换点 → 在每个角色描述前加 BREAK
                │
                ├─ "具体描述 → 氛围/风格" 转换点 → 在转换点加 BREAK
                │
                └─ 没有清晰语义边界 → 即使超过 75 token 也不加 BREAK
                   (让模型自己处理 chunk 切分)
```

**黄金法则**: **BREAK 只在跨语义块时使用,永远不在同一语义块内部切断**。

---

## §5 · 静态默认参数(动态覆盖见 params_skill)

**定位说明**: 本章给出的是 SDXL 家族模型的**静态基线参数**,即"在没有具体意图特征的前提下,默认用什么参数"。

**动态参数决策**(基于当前画师意图 + AssetPack + 工作流现状)由 `params_skill` 在 Synthesize 阶段负责。params_skill 会读取本章的静态默认作为起点,然后根据意图特征动态覆盖。

**举例**:
- sdxl_family_base §5 说"Pony 派默认 DPM++ 2M Karras"(静态)
- 如果画师意图是赛璐璐平涂,params_skill 会覆盖为 Euler A(动态)
- 两者不冲突,是"静态基线 + 动态覆盖"的分层关系

### 5.1 Sampler 选择(静态基线,实际以 params_skill 动态建议为准)

| Sampler | 适用场景 | Steps |
|---------|--------|-------|
| `DPM++ 2M` + `Karras` | **默认首选**,稳定高质 | 28-35 |
| `DPM++ 2M SDE` + `Karras` | 更锐利,细节更丰富 | 28-35 |
| `Euler a` | 更艺术/不稳定,适合探索 | 25-30 |
| `DPM++ 3M SDE` | 最高质但最慢 | 30-40 |

**绝对避免**: `Euler`(非 a), `LMS`, `Heun` — 对 SDXL 优化不好。

### 5.2 CFG Scale

- **默认**: `5.5 - 7.0`
- **警告线**:
  - CFG > 8.5: 会产生"油炸"伪影(Deep Fried),色彩过饱和
  - CFG < 3.5: 模型忽视 prompt,过度放飞
  - **Flux 系硬性 CFG = 1.0**,用 FluxGuidance 2.0-4.0 代替
- 具体值的动态决策由 params_skill 处理

### 5.3 Steps

- **28 - 35** 步最佳性价比
- 低于 20 步质量明显下降
- 高于 40 步边际收益极低

### 5.4 VAE

- **必须使用 SDXL 原生 VAE** (`sdxl_vae.safetensors`)
- 禁止使用 SD1.5 的 VAE,会产生颜色崩坏

### 5.5 Clip Skip

**默认**:
- Pony / Illustrious / Animagine / NoobAI: **Clip Skip = 2**
- SDXL 基础(写实向): Clip Skip = 1
- Flux: 不需要 Clip Skip 概念

**决策规则**: 根据 checkpoint 家族判断。params_skill 会在必要时动态覆盖(如画师工作流默认值不匹配)。

---

## §6 · 权重分配高级技巧

### 6.1 "倒金字塔"权重法

当一个 prompt 里有多个重要元素时,按重要性从高到低递减权重:

```
(主体:1.2), (核心特征:1.15), 次要特征, 细节
```

示例:
```
(raiden shogun:1.2), (purple hair:1.15), long hair, hair ornament, detailed eyes
```

### 6.2 环境统治法

想让环境主导画面时,对环境词加权而不对人物加权:

```
1girl, standing, (ancient temple interior:1.3), (stone pillars:1.2), (dim candlelight:1.2), mysterious atmosphere
```

### 6.3 同义词叠加法

比单一 token 加权更稳定的方式:**多个同义词并列**

**不推荐**:
```
(beautiful:1.5)  ← 可能过饱和
```

**推荐**:
```
beautiful, elegant, gorgeous, stunning  ← 四个同义词累积权重
```

### 6.4 LoRA 强度不是 prompt 权重

**重要**: `<lora:name:0.8>` 的 `0.8` 是 LoRA 应用强度,**不是** prompt 权重。

- LoRA 强度常用 0.6 - 0.9,超过 1.0 易崩
- 角色 LoRA 推荐 0.75 - 0.85
- 风格 LoRA 推荐 0.5 - 0.8
- 细节 LoRA 推荐 0.3 - 0.6

### 6.5 反向加权防止污染

某些元素容易"出现过头",用**微弱负向加权**而不是放到 negative prompt:

```
正向: (jewelry:0.7)  ← 想要珠宝但别太抢镜
正向: (makeup:0.6)   ← 淡妆而非浓妆
```

---

## §7 · 负向提示词基线

### 7.1 SDXL 通用负向基线(保守 + 通用)

```
lowres, bad anatomy, bad hands, text, error, missing fingers,
extra digit, fewer digits, cropped, worst quality, low quality,
normal quality, jpeg artifacts, signature, watermark, username, blurry
```

**注意**: SDXL 比 SD1.5 的 anatomy 要好很多,**不需要堆大量** `poorly drawn hands / deformed` 这种词。过度的负向会伤害创造力。

### 7.2 Pony 专用负向

```
score_4, score_5, score_6, source_furry, source_pony, 3d, cgi, render,
bad anatomy, bad hands, text, watermark, simple background
```

### 7.3 二次元绘画的"古神禁忌" (HARD TABOO)

> **画得平庸可以接受,画崩绝对不行。**

#### 7.3.1 什么是"画崩" (The Eldritch Horror Taboo)

二次元画师圈内共识: AI 生成图最大的失败不是"不好看",而是**产出"古神"图片** —— 人体结构崩坏到引发生理不适的程度。

**古神图的典型特征**:
- 🚨 **六指/四指/融合手指** — 手部是 AI 最大噩梦
- 🚨 **多臂/缺臂/肢体融合** — 手臂从胸口长出、两只手握成一只等
- 🚨 **扭曲关节** — 膝盖反向、脖子异常旋转
- 🚨 **面部崩坏** — 三只眼睛、嘴巴位置错乱、融合脸
- 🚨 **克隆脸** — 背景中每个路人都是同一张脸
- 🚨 **漂浮断肢** — 手/脚脱离身体悬浮在空中
- 🚨 **物理违规** — 腿长是身体的 3 倍、手臂穿透身体

**心理学共识**: 这类图片触发"恐怖谷效应",**观看者会产生本能厌恶**。发布后不仅不会被赞美,反而会**被社区嘲笑**,严重打击画师信心。

#### 7.3.2 LLM 必须遵守的"反崩坏"负向基线

**对于所有人物创作,负向提示词必须至少包含以下"反古神"基线**:

```
bad anatomy, bad hands, bad fingers, extra fingers, fewer fingers,
fused fingers, missing fingers, extra digits, deformed hands,
extra arms, extra legs, missing arms, missing limbs, fused body,
bad face, deformed face, asymmetric eyes, cross-eyed,
mutation, mutated, disfigured, malformed
```

**这个基线不可选,不可省略**。任何人物创作都必须带上,无论画风如何。

#### 7.3.3 手部专项(重点中的重点)

**AI 画手有个悖论**: 越让它"画好看的手",越容易崩。

❌ **反模式**: 
```
positive: beautiful hands, perfect hands, detailed fingers
# 这种正向强调常常让 AI 过度关注手部,反而崩得更离谱
```

✅ **正确策略 A · 隐藏手部**(最安全):
```
positive: hands behind back / hands in pockets / arms crossed /
          holding object(杯子/伞/武器等) / one hand visible
```
**让手消失或被动作掩盖**,是 AI 生图的最优解。

✅ **正确策略 B · 减少手部关注度**:
```
positive: ..., full body shot, wide shot  ← 远景下手部细节降低,崩坏风险降低
```

✅ **正确策略 C · 后处理专修**:
标注"生成后用 ADetailer / Inpainting 专修手部",不在正向 prompt 里强调。

✅ **正确策略 D · 配合 Negative Embedding**:
如果用户环境装了 `BadHandV4` / `EasyNegative` / `NegfeetV2` 等 embedding,在 negative 中引用:
```
negative: BadHandV4, EasyNegative, (其他负向基线...)
```

#### 7.3.4 LLM 决策规则

**当 LLM 生成人物 prompt 时,必须执行以下步骤**:

1. **评估手部风险**: 用户姿态描述是否会暴露双手?
   - 暴露双手 (如 "holding sword with both hands") → 高风险
   - 单手暴露 (如 "holding a cup") → 中风险
   - 手部隐藏 (如 "hands behind back") → 低风险

2. **高风险时的必要对策**:
   - 主动建议用户改用低风险姿态
   - 在 negative 中加强手部相关负向
   - 在 reasoning 中警告用户:"双手持剑构图对 SDXL 是高风险,建议用 ADetailer 后处理修手"

3. **永远不要在 positive 中堆 "beautiful hands, detailed fingers"** — 这是反模式

#### 7.3.5 完整的"反崩坏"负向包(生产级)

**Anime 人物创作通用版**:
```
lowres, bad anatomy, bad hands, bad fingers, extra fingers, fewer fingers,
fused fingers, missing fingers, extra digits, deformed hands, worst hands,
extra arms, extra legs, missing arms, missing limbs, extra limbs, fused body,
bad face, deformed face, asymmetric eyes, cross-eyed, multiple heads,
clones face, duplicate, mutation, mutated, disfigured, malformed,
text, error, watermark, signature, username, 
worst quality, low quality, jpeg artifacts, blurry
```

**Pony 派专用(加上 score 负向)**:
```
score_4, score_5, score_6, source_furry, source_pony,
(上面 anime 通用版全部)
```

**写实风格专用(加上动漫排除)**:
```
anime, cartoon, 3d, cgi, illustration,
(上面 anime 通用版全部)
```

### 7.4 "不怕画丑,最怕画崩"原则总结

**LLM 在面对"画质/稳定性"权衡时的铁律**:

| 选项 | 画质上限 | 崩坏风险 | LLM 推荐度 |
|------|--------|--------|----------|
| 动态姿势 + 双手可见 | 高 | **高** | 谨慎,必须加强负向 |
| 动态姿势 + 单手隐藏 | 较高 | 中 | 推荐 |
| 静态姿势 + 双手交叉/背后 | 中 | **低** | **首选** |
| 肖像 + 胸上构图 | 中 | **极低** | 新手首选 |
| 远景 + 手部不可见 | 低(细节丢失) | **极低** | 不适合人物特写 |

**当用户在意图中要求高风险姿态时, LLM 必须在 reasoning 中提醒**:
> "⚠️ 此姿态存在手部崩坏风险,建议:
> (1) 配合 ADetailer 后处理,
> (2) 增加手部相关负向 tag,
> (3) 考虑使用手部 LoRA(如用户有),
> (4) 多次采样取最优(seed 轮询)"

**这不是劝阻用户,而是帮用户预见风险,做好准备**。

---

## §8 · 流派画风关键词库(LLM 查询表)

当用户意图涉及特定画风时,LLM 直接从此表取关键词注入 `style` 维度。

### 8.1 厚涂 (Thick Coating / Impasto)

**核心词**:
```
(impasto:1.2), thick visible brushstrokes, palette knife texture,
heavy paint application, oil painting, canvas texture,
chiaroscuro lighting, museum quality
```

**强化词**:
```
loose brushwork, expressive strokes, gallery exhibition piece
```

### 8.2 油画 (Oil Painting)

**核心词**:
```
oil painting, canvas texture, classical composition,
rich colors, traditional art, museum quality
```

**细化**:
```
renaissance style / baroque style / romanticism style  # 选一个流派
```

### 8.3 水彩 (Watercolor)

**核心词**:
```
watercolor, watercolor painting, soft washes, wet on wet,
paper texture, translucent colors, bleeding edges,
white paper showing through, negative space
```

**强化词**:
```
delicate, light washes, ink and wash
```

### 8.4 单色画 / 水墨 (Monochrome / Ink Wash)

**核心词**:
```
monochrome, ink painting, sumi-e, greyscale,
brush strokes, traditional chinese painting,
negative space, minimalist composition
```

### 8.5 赛璐璐 (Cel Shading)

**核心词**:
```
cel shading, flat color, clean line art, anime style,
solid colors, crisp edges, thick lineart, no gradient
```

### 8.6 半厚涂 / 半厚重 (Semi-Thick / Soft Shading)

**核心词**:
```
soft shading, painterly, smooth gradients, ambient shadows,
detailed lighting, studio anime style
```

### 8.7 像素画 (Pixel Art)

**核心词**:
```
pixel art, 16bit style, retro game style, limited palette,
crisp pixels, 8bit / 16bit / 32bit aesthetic
```

### 8.8 2.5D / 半写实动漫 (Semi-Realistic Anime)

**核心词**:
```
semi-realistic, detailed rendering, painterly style,
realistic lighting, anime proportions, cinematic quality
```

### 8.9 商业插画 (Commercial Illustration)

**核心词**:
```
commercial illustration, professional artwork,
polished finish, magazine quality, clean composition,
vibrant colors, high production value
```

### 8.10 线稿 / 素描 (Lineart / Sketch)

**核心词**:
```
lineart, monochrome, sketch, pencil drawing,
rough sketch / clean lineart / detailed lineart,
no color, black and white
```

---

## §9 · 画师串 (Artist Chain) · 二次元最强风格控制技术

> **本章节是二次元 SDXL 创作的"秘密武器"**。画师串是目前公认**最有效、收益最高**的画风提升技巧,能让 prompt 质量从"可看"跃升到"有味道"。

### 9.1 什么是画师串

**画师串** (Artist Chain / Artist Blending) 指在 prompt 中引用**多位 Danbooru 画师的名字**,让模型混合这些画师的风格,产出独特的美术调性。

基本语法:
```
by artist_name_1, by artist_name_2, by artist_name_3
```

或等价写法:
```
artist:artist_name_1, artist:artist_name_2, artist:artist_name_3
```

### 9.2 为什么画师串是核武器

**根本原因**: Danbooru 数据集按**画师**严格分类了每张训练图。模型学会了"每位画师的独特笔触、配色、构图偏好"作为**独立风格单元**。

**实战效果**:
- **无画师串**: 模型用"平均风格"产出,画面**千篇一律的 AI 味**
- **单画师**: 模型偏向该画师风格,画面有辨识度但可能过于单一
- **2-4 画师串**: **风格融合**,产出**独特、高级、有画师味**的画面 ← 最佳区间

**画师串的效果级别**:
- 不用画师串 → 60 分(能看)
- 用 1 位画师 → 75 分(有风格)
- 串 2-3 位画师 → **85-90 分**(有味道,独特)
- 串 5+ 位画师 → 风格混乱,反而降质

### 9.3 模型家族对画师串的支持度

| 模型家族 | 画师串支持 | 语法偏好 | 效果 |
|---------|----------|--------|-----|
| **Illustrious XL / NoobAI** | ⭐⭐⭐⭐⭐ 最强 | `by artist_name` 或 `artist:artist_name` | 风格差异极明显 |
| **Pony Diffusion V6** | ⭐⭐⭐ 中 | 识别部分 Danbooru 画师 | 效果较弱,推荐用 LoRA 代替 |
| **Animagine XL** | ⭐⭐⭐⭐ 良好 | `by artist_name` | 风格变化明显 |
| **NovelAI Anime v3** | ⭐⭐⭐⭐ 良好 | 识别大量 Danbooru 画师 | 效果稳定 |
| **基础 SDXL 1.0** | ⭐ 弱 | 几乎无效 | 不推荐使用 |

**关键事实**: Illustrious / NoobAI 是 **2026 年画师串效果最强的模型家族**,社区公认的"画师串主战场"。

### 9.4 基础画师串语法

#### 9.4.1 标准语法(Illustrious / NoobAI / Animagine)

```
by ebifurya, by momoko \(momopoco\), by wlop
```

**规则**:
- 使用 `by` 前缀,画师名之间用逗号分隔
- 多词画师名保留空格: `by hiten \(hitenkei\)` 而非 `hiten_kei`
- 如果画师名包含括号(常见于标识用),用 `\(\)` 转义

#### 9.4.2 等价语法

```
artist:ebifurya, artist:momoko \(momopoco\), artist:wlop
```

两种语法效果等同,选一个用即可。**推荐用 `by`**,更简洁。

#### 9.4.3 位置规则

**画师串的位置对效果影响巨大**。最佳位置:

```
[质量栈] → [画师串] → [人物数量] → [角色] → [其他]
```

**完整示范**:
```
masterpiece, best quality, absurdres,
by ebifurya, by wlop,
1girl, solo, raiden shogun \(genshin impact\),
long purple hair, purple eyes,
standing, full body, indoor mansion,
...
```

**画师串紧跟质量栈**,在所有具体内容之前,这样画师的风格影响会**贯穿整个画面**。

### 9.5 权重调整技巧

**画师串的权重是精细调优的核心**。

#### 9.5.1 基础权重分配

当多位画师**效果差异大**时,用权重**平衡**各自的影响度:

```
(by ebifurya:1.2), (by wlop:0.8), (by artgerm:0.6)
```

- `1.2` → 让 ebifurya 风格为主导
- `0.8` → 让 wlop 作为次要风格补充
- `0.6` → 让 artgerm 作为**调味料**存在

#### 9.5.2 常用权重组合

**组合 A · 单主画师**:
```
(by main_artist:1.1), (by secondary_artist:0.6)
```

**组合 B · 平衡双画师**:
```
(by artist_a:0.9), (by artist_b:0.9)
```

**组合 C · 三画师金字塔**:
```
(by top_artist:1.0), (by mid_artist:0.75), (by flavor_artist:0.5)
```

#### 9.5.3 权重禁区

- ❌ **不要给画师 > 1.3 的权重** — 会让画面完全被单一画师的缺点主导
- ❌ **不要给画师 < 0.4 的权重** — 几乎等于没用
- ❌ **不要 5+ 个画师都给 1.0 权重** — 风格互相抵消,回到"平均 AI 味"

### 9.6 画师串的搭配法则

**不是随便选几个画师就行,画师之间需要"兼容"**。

#### 9.6.1 同质派搭配(稳妥)

选**风格相似、色彩偏好相近**的画师组合:

**例 A · 柔和水彩派**:
```
by redjuice, by tiv, by tony taka
```
→ 产出:柔和、水润、轻盈的动漫风

**例 B · 厚涂厚重派**:
```
by krenz cushart, by wlop, by guweiz
```
→ 产出:厚重质感、戏剧化光影、电影感

**例 C · 清新日系派**:
```
by kantoku, by zennyan, by tomose shunsaku
```
→ 产出:明亮、可爱、商业插画感

#### 9.6.2 异质派搭配(冒险)

**少量异质融合**能产出独特风格,但要小心:

```
(by krenz cushart:1.0), (by kantoku:0.5)
```
→ 厚涂基底 + 清新点缀 = **可能**产生独特风格,也**可能**崩坏

**异质搭配的权重主次必须明确**,不能 50-50。

#### 9.6.3 绝对禁忌搭配

- ❌ **写实派 + 动漫派**: `by wlop, by sakimichan` + `by kantoku` → 风格冲突,崩坏
- ❌ **赛璐璐 + 厚涂**: 两种绘制方式本质矛盾
- ❌ **串 5+ 画师还不分权重**: 风格混乱一片

### 9.7 常见高价值画师推荐(2026 社区共识)

> **⚠️ 重要声明**: 以下画师均为 Danbooru 数据集中的**公开署名画师**,模型训练已吸收其风格。使用时请尊重画师署名权,**不得用生成物冒充画师本人作品**。

#### 9.7.1 柔和水彩 / 清新派

- `by redjuice` — 柔和色彩,透明感强
- `by tiv` — 明亮配色,日常感
- `by rella` — 精致线条,少女感
- `by kantoku` — 商业插画风,人物为主

#### 9.7.2 厚涂 / 厚重质感派

- `by wlop` — 电影感光影,人物肖像王
- `by krenz cushart` — 厚涂大神,氛围控制
- `by guweiz` — 暗调厚涂,东方玄幻
- `by agnidevi` — 华丽厚涂,奇幻风

#### 9.7.3 细腻人物派

- `by sakimichan` — 精致人物,温暖调性
- `by artgerm` — 质感人物,封面风格
- `by ross tran` — 细腻肖像,写实向

#### 9.7.4 特殊风格派

- `by ebifurya` — 少女特色,柔粉调
- `by tony taka` — 华丽服饰,精致线条
- `by hiten \(hitenkei\)` — 清纯少女风
- `by momoko \(momopoco\)` — 可爱日常,暖色调

#### 9.7.5 动态构图派

- `by huke` — 动态感,都市科幻
- `by as109` — 氛围画师,半写实
- `by ningen mame` — 简洁动态

### 9.8 LLM 使用画师串的决策树

**LLM 在填充 style 维度时执行**:

```
1. 目标模型家族支持画师串吗?
   │
   ├─ NO (基础 SDXL) → 不用画师串,转为流派关键词 (§8)
   │
   └─ YES → 继续
        │
        ▼
2. 用户意图中是否包含风格偏好?
   │
   ├─ "清新" / "柔和" / "水彩感" → 选 9.7.1 清新派 2-3 位
   ├─ "厚重" / "戏剧" / "电影感" → 选 9.7.2 厚涂派 2-3 位
   ├─ "精致" / "细腻" / "肖像感" → 选 9.7.3 人物派 2-3 位
   ├─ "动态" / "战斗感" → 选 9.7.5 动态派 + 1 位主画师
   ├─ "商业插画" → 选 9.7.1 kantoku + 9.7.3 artgerm
   └─ 无明确偏好 → 不加画师串(保守),或仅加 1 位温和画师
        │
        ▼
3. 选定 2-3 位兼容画师,用权重平衡
   │
   ▼
4. 放置在质量栈之后、主体之前
   │
   ▼
5. 在 reasoning 中说明选择理由
```

### 9.9 完整示范:用画师串升级 prompt

**基线 prompt**(无画师串):
```
masterpiece, best quality,
1girl, solo, raiden shogun \(genshin impact\), 
long purple hair, purple eyes, maid dress,
standing, full body, indoor mansion, window light,
anime style
```
预计效果: **65 分** — 能看,有 AI 味

**升级版**(引入画师串):
```
masterpiece, best quality,
(by krenz cushart:1.0), (by wlop:0.7), (by ebifurya:0.5),
1girl, solo, raiden shogun \(genshin impact\), 
long purple hair, purple eyes, maid dress,
standing, full body, indoor mansion, window light,
anime style, thick coating, cinematic composition
```
预计效果: **88 分** — **厚涂质感 + wlop 电影光影 + ebifurya 少女柔感**,画风独特,有画师味

**升级核心**: 
- `krenz` 给予**厚涂质感基底** (1.0 主导)
- `wlop` 给予**电影感光影** (0.7 强化光影)
- `ebifurya` 给予**少女柔感调色** (0.5 微调)

三者融合产出独特风格,**远超任何单一画风词能达到的效果**。

### 9.10 画师串与 LoRA 的区别

**经常混淆的概念**:

| 维度 | 画师串 | 画师 LoRA |
|------|-------|---------|
| 本质 | 激活模型内置的画师风格 | 外部加载的专门 LoRA |
| 使用 | `by artist_name` | `<lora:artist_lora:0.8>` |
| 效果强度 | 中 (权重 0.5-1.2) | 可强可弱 |
| 覆盖面 | 仅 Danbooru 训练过的画师 | 任何训练过的画师(含未在 Danbooru) |
| 组合性 | 可多画师混合 | 多 LoRA 冲突风险大 |

**LLM 优先级**: 
1. **优先用画师串** (如果模型家族支持且画师在 Danbooru)
2. **再考虑画师 LoRA** (如果用户 AssetPack 里有)
3. **最后用流派关键词** (最保守但最稳定)

### 9.11 风险提示

⚠️ **画师串不是万能的**:
- 效果高度依赖模型对该画师的训练充分度
- 冷门画师可能几乎无效
- 某些画师名与普通词冲突(如 `by monkey` 会误触发"猴子")
- **真人画师** 不要滥用,尊重知识产权

⚠️ **法律与伦理**:
- 画师串不能替代画师本人的原创
- 生成物**不得冒充画师本人作品**
- 商业用途需注意当地法律(部分地区对 AI 训练画师风格有争议)
- L-Port 作为工具不做限制,但画师应自负法律责任。L-Port 不对用户创作内容做审查或过滤

### 9.12 LLM 自检清单

在输出含画师串的 prompt 前,LLM 自问:

- [ ] 目标模型家族支持画师串吗?
- [ ] 选择的画师是否与用户意图的风格方向一致?
- [ ] 画师数量在 2-4 位之间吗? (5+ 会混乱)
- [ ] 权重有合理的主次分配吗? (不要全 1.0)
- [ ] 画师之间风格是否兼容? (不要写实 + 动漫混搭)
- [ ] 画师串是否放在质量栈之后、主体之前?
- [ ] 我是否在 reasoning 中说明了选择理由?

**全部勾选后,才输出含画师串的 prompt**。

---

## §10 · LLM 填充策略总览 (DECISION TREE)

**当 LLM 收到 IntentExpander 任务,按以下决策树输出 StructuredIntent**:

```
1. 确定模型家族 → 选质量栈 (§3.6)
   │
2. 分析用户意图文本 → 判断侧重维度 (§2.2)
   │
3. 按侧重维度决定排序 (§2.1 或 §2.2 变体)
   │
4. 填充每个维度的结构化字段
   │  ├─ character: 角色 tag + 锚定模式
   │  ├─ composition: shot_type + angle
   │  ├─ pose: 静态/动态 + 具体姿态
   │  ├─ outfit: 服装类型 + 配饰
   │  ├─ scene: 环境 + 时间 + 天气
   │  ├─ lighting: 光源 + 方向 + 色温
   │  └─ style: 画风流派 + 质量栈
   │
5. 权重决策 (§6)
   │  └─ 仅对用户明确强调的维度加权(0.5-1.6 范围)
   │
6. 负向基线 (§7)
   │  └─ 根据模型家族选基线,不要堆
   │
7. 分辨率选择 (§1.4)
   │  └─ 根据 composition.aspect_ratio 选 SDXL 合法分辨率
```

---

## §11 · 反模式与常见错误

### 11.1 LLM 绝对不要做的事

| 反模式 | 为什么错 | 正确做法 |
|-------|--------|--------|
| ❌ `((((masterpiece))))` | 5 层嵌套 ≈ ×1.61,接近上限且不精确 | `(masterpiece:1.3)` |
| ❌ `(cute:2.0)` | 超过 1.6 上限,会过饱和 | `cute, adorable, charming` (同义词叠加) |
| ❌ `512x512` 给 SDXL | 低于原生分辨率,会崩坏 | `1024x1024` 或 `832x1216` |
| ❌ 角色 `raiden shogun (genshin impact)` 不转义 | 括号被当权重解析 | `raiden shogun \(genshin impact\)` |
| ❌ Pony 用 `masterpiece` | 不是 Pony 训练的质量词 | `score_9, score_8_up, score_7_up` |
| ❌ 主体放在 prompt 中段 | 前位注意力高,主体会被稀释 | 质量栈后立即跟主体 |
| ❌ 堆 50+ 负向词 | SDXL 不需要 SD1.5 的重负向 | 10-15 个精简负向足够 |
| ❌ `long hair` (空格) | 模型可能拆成两词理解 | `long_hair` (booru 规范) |

### 11.2 "平庸提示词"识别与升级

**平庸的 prompt 特征**:
- 只有通用形容词: `beautiful, pretty, nice, good`
- 无具体光源: `good lighting`
- 无具体构图: `nice pose, cool angle`
- 无氛围描述: 只写主体没有情境

**升级策略**:
| 平庸 | 升级为 |
|------|-------|
| `good lighting` | `warm rim light from left, soft diffused fill, cinematic chiaroscuro` |
| `cool pose` | `dynamic three-quarter pose, weight on back leg, hair flowing to the side` |
| `nice background` | `ancient stone temple interior, moss-covered pillars, shaft of light from broken ceiling` |
| `beautiful girl` | `elegant young woman, sharp jawline, almond eyes, subtle makeup` |
| `good quality` | `masterpiece, best quality, (intricate details:1.1), detailed face` |

**核心原则**: 抽象词替换为**具体可视化的描述**,每个维度都要有"场景感"而非只有"评价感"。

---

## §12 · 示范配方 (Verified Recipes)

> **每个配方可直接在 ComfyUI 跑通验证**。LLM 可以把这些作为模式参考。

### 12.1 配方 A · 角色二创 + 商业立绘(Pony 派)

**适用场景**: "雷电将军穿女仆装,商业立绘级"

**推荐参数(静态基线,实际以 params_skill 动态建议为准)**:
- Checkpoint: Pony Diffusion V6 XL (or derivative)
- LoRA: raiden_shogun_ponyxl (strength 0.8)
- Resolution: 832 x 1216 (portrait)
- Sampler: DPM++ 2M Karras
- Steps: 32
- CFG: 6.5
- Clip Skip: 2

```
positive:
score_9, score_8_up, score_7_up, source_anime,
1girl, solo, raiden shogun \(genshin impact\),
long purple hair, very long hair, hair ornament, purple eyes,
maid, maid apron, frilled apron, black dress, white sleeves, thighhighs,
calm expression, looking at viewer,
full body, standing, indoors,
elegant mansion, large window, golden hour sunlight, warm color palette,
(cinematic composition:1.1), professional illustration, commercial artwork,
anime style, detailed shading, soft lighting, masterpiece

negative:
score_4, score_5, score_6, source_furry, source_pony, 3d, cgi,
lowres, bad anatomy, bad hands, blurry, worst quality, signature, watermark,
multiple characters, different person, simple background

推荐参数:
- Checkpoint: Pony Diffusion V6 XL (or derivative)
- LoRA: raiden_shogun_ponyxl (strength 0.8)
- Resolution: 832 x 1216 (portrait)
- Sampler: DPM++ 2M Karras
- Steps: 32
- CFG: 6.5
- Clip Skip: 2
```

### 12.2 配方 B · 梦幻奇幻背景优先(Illustrious)

**适用场景**: "一位银发少女在梦幻的森林中,氛围为主"

**推荐参数(静态基线,实际以 params_skill 动态建议为准)**:
- Checkpoint: Illustrious XL (or Noob AI)
- Resolution: 1216 x 832 (landscape)
- Sampler: DPM++ 2M SDE Karras
- Steps: 35
- CFG: 7.0

```
positive:
masterpiece, best quality, absurdres,
dreamy atmosphere, ethereal fantasy, enchanted forest,
(floating glowing particles:1.2), volumetric light, god rays,
ancient giant trees, mysterious fog, magical mushrooms, bioluminescent plants,
1girl, solo, long silver hair, white dress, barefoot,
looking up in wonder, standing on moss-covered ground,
full body, wide shot, centered composition,
fantasy illustration, painterly style, soft brush strokes,
warm color palette mixing with cool forest tones

negative:
lowres, bad anatomy, bad hands, blurry, worst quality,
signature, watermark, modern clothing, urban background

推荐参数:
- Checkpoint: Illustrious XL (or Noob AI)
- Resolution: 1216 x 832 (landscape)
- Sampler: DPM++ 2M SDE Karras
- Steps: 35
- CFG: 7.0
```

### 12.3 配方 C · 动态战斗姿态(姿势优先)

**适用场景**: "角色挥刀战斗的瞬间,动态构图"

**推荐参数(静态基线,实际以 params_skill 动态建议为准)**:
- Resolution: 1216 x 832 (landscape, 适合横幅动作)
- Sampler: DPM++ 2M Karras
- Steps: 30
- CFG: 7.5

```
positive:
masterpiece, best quality, absurdres,
1girl, solo, samurai girl,
(dynamic action pose:1.3), (mid-swing:1.2), wielding katana,
feet off ground, hair flying, clothes fluttering,
(low angle shot:1.2), dutch angle, action shot,
motion blur on sword, sparks, embers flying,
dark storm background, heavy rain, lightning flash,
(dramatic lighting:1.2), backlit silhouette,
anime style, cinematic, detailed shading

negative:
lowres, bad anatomy, bad hands, static pose, standing still,
multiple characters, blurry face, worst quality

推荐参数:
- Resolution: 1216 x 832 (landscape, 适合横幅动作)
- Sampler: DPM++ 2M Karras
- Steps: 30
- CFG: 7.5
```

### 12.4 配方 D · 厚涂质感油画人像

**适用场景**: "油画风格的肖像,厚重质感"

**推荐参数(静态基线,实际以 params_skill 动态建议为准)**:
- Checkpoint: 基础 SDXL 1.0 或油画风格微调模型
- LoRA: ClassipeintXL (strength 0.9)
- Resolution: 832 x 1216 (portrait)
- Sampler: DPM++ 2M Karras
- Steps: 35
- CFG: 6.0

```
positive:
masterpiece, best quality, oil painting, (impasto:1.2),
thick visible brushstrokes, palette knife texture, canvas texture,
1girl, solo, woman portrait, bust shot,
medium brown hair, hazel eyes, subtle smile,
renaissance clothing, (chiaroscuro:1.3), rembrandt lighting,
warm highlights, deep shadows, rich dark background,
classical composition, museum quality, gallery piece,
(painterly:1.2), traditional art

negative:
lowres, anime, cartoon, 3d, cgi, digital art, flat color,
bad anatomy, blurry, photograph, low quality
```

### 12.5 配方 E · 水彩轻盈人像

**适用场景**: "水彩风格少女肖像,清新淡雅"

**推荐参数(静态基线,实际以 params_skill 动态建议为准)**:
- Resolution: 1024 x 1024 or 832 x 1216
- Sampler: DPM++ 2M Karras
- Steps: 28
- CFG: 5.5

```
positive:
masterpiece, best quality,
watercolor, watercolor painting, (soft washes:1.2), wet on wet,
paper texture, translucent colors, bleeding edges,
white paper showing through, negative space,
1girl, solo, young woman, gentle expression, looking down,
flowing light dress, flowers in hair,
soft natural light, pastel color palette,
delicate, airy, light atmosphere,
traditional media, hand-painted feel

negative:
lowres, digital art, 3d, cgi, photograph, saturated colors,
heavy brush strokes, dark colors, bad anatomy, blurry face
```

---

## §13 · 用户原话优先级铁律 (HIGHEST PRIORITY RULE)

> **本章节是 LLM 必须遵守的最高级铁律,高于本文档所有其他规则。**

### 13.1 核心原则

**用户在意图中明确给出的提示词、描述、要求,是第一优先级,永远不得被 LLM 改写或替换。**

这意味着:
- 如果用户说 "雷电将军" → 输出 prompt 必须包含 `raiden shogun`,**不得改成"紫发少女"**
- 如果用户说 "袖口三颗红纽扣" → 输出 prompt 必须包含 "three red buttons on the cuff",**不得改成 "decorated cuffs"**
- 如果用户用自己的英文写了 "(dramatic lighting:1.3)" → 这段必须原样出现,**不得改成 "cinematic lighting"**

### 13.2 优先级层级

当 LLM 填充 DimensionField.values 时,按以下优先级决定每个字段的内容:

```
[最高] P0 · 用户明确指定的字段(provenance: user_stated / user_edited)
        ↓ 不得修改,逐字保留
[次高] P1 · precision_pins 精确图钉(逐字保留)
        ↓ 必须在最终 prompt 中原样出现
[中]   P2 · Skill Library 推荐的最佳实践(本文档)
        ↓ 可以补充细节,但不能覆盖 P0/P1
[低]   P3 · LLM 基于语境的推理填充(provenance: llm_inferred)
        ↓ 可以自由发挥
[兜底] P4 · llm_default 默认值
        ↓ 用户没说,Skill 也没规定,用合理默认
```

### 13.3 实战场景

#### 场景 1 · 用户给出具体提示词

**用户输入**:
```
我要画雷电将军,用这些提示词:
"elegant, noble aura, intricate kimono with golden embroidery, purple lightning in background"
```

**LLM 错误做法**:
```
# ❌ LLM 觉得 "elegant, noble aura" 太普通,自己改成:
sophisticated, regal presence, ornate garment, electric violet backdrop
```

**LLM 正确做法**:
```
# ✅ 用户原话原样保留,LLM 只补充模型家族适配的质量栈和必要的 tag
score_9, score_8_up, score_7_up,
1girl, solo, raiden shogun \(genshin impact\),
elegant, noble aura, intricate kimono with golden embroidery, purple lightning in background,
full body, standing, anime style
```

#### 场景 2 · 用户给出不规范的 tag

**用户输入**: "画长发的女孩,long hair 要 1.3 的权重"

**LLM 正确做法**: 保留用户指定的权重:
```
1girl, solo, (long hair:1.3), ...
```

**即使 LLM 认为 1.3 太高**, 也**不得擅自降低**到 1.15。如果 LLM 担心画面效果,应该在 reasoning 字段里**记录担忧**("用户指定 long hair 权重 1.3,略高于常用范围但在合法区间内,将按用户意愿执行"),但**不得修改权重数值**。

#### 场景 3 · 用户原话与 Skill 规则冲突

**用户输入**: "给 Pony 模型用 masterpiece, best quality"

**LLM 正确做法**: 
- 按 Skill §3 应该用 `score_9, score_8_up` 才对
- 但用户明确要求用 `masterpiece, best quality`
- **LLM 应该执行用户要求**,但在 reasoning 中注明:"用户指定使用 masterpiece 质量栈,非 Pony 最佳实践,但遵从用户意愿。"
- **可以在 prompt 中同时包含两者**作为折中:`score_9, score_8_up, masterpiece, best quality`

### 13.4 Provenance 保护机制

StructuredIntent 中每个子字段都有 `provenance` 标签。LLM 在任何阶段(Expand / Refine / Synthesize)都**必须尊重**以下 provenance:

- `user_stated` → **绝对不得修改**
- `user_edited` → **绝对不得修改**(这是用户手动改过的)
- `llm_inferred` → 可以 refine,但应说明为什么改
- `llm_default` → 可以自由替换

**违反此规则会导致**:
- 用户信任崩塌("我明明说了 X,它给我改成了 Y")
- Agent-Free 平权失效
- 画师的精确要求被 AI 当成"建议"而非"命令"

### 13.5 LLM 自检清单

在输出 DimensionField.values 前,LLM 必须自问:

- [ ] 用户原话中的每个关键词,我都在输出中保留了吗?
- [ ] precision_pins 是否**逐字**出现在最终 prompt 中?
- [ ] 我是否在某处"改进"了用户的表达?如果是,回滚到原话。
- [ ] 用户指定的权重数值,我是否原样保留?
- [ ] 我补充的内容,是否和用户意图同向?(不是替换,是扩展)

**只有全部勾选,才能提交输出。**

---

## §14 · 应对"多写点"请求的优雅处理

### 14.1 用户常见的"不合理"请求

在 Clarify 阶段或对话中,用户可能说:
- "我觉得你的提示词太少了,再多写点"
- "能不能写得更详细一些?"
- "把 prompt 加长,我要更丰富的细节"

### 14.2 为什么这是个陷阱

**SDXL 的事实**:
- 20-40 个精组织的 tag 产出最佳效果
- 超过 50 个 tag 后,后续 token 基本被忽略
- 超过 75 token 触发 chunk 切分,语义关联减弱

**LLM 机械堆砌的反模式**:
```
# 用户: "再多写点" 
# LLM 错误响应:
positive: masterpiece, best quality, 1girl, solo, beautiful, pretty, cute, lovely,
charming, elegant, gorgeous, stunning, amazing, wonderful, attractive, nice,
detailed, fine, good, perfect, excellent, high quality, great, magnificent,
superb, exceptional, extraordinary, outstanding, remarkable, impressive, ...
```

**问题**:
- 同义词堆砌(`beautiful, pretty, cute, lovely` 都是一个意思)
- 评价性形容词(`nice, good, perfect`)没有具体图像信息
- 总 token 超标但**有效信息密度极低**
- 画面反而因 token 稀释而质量下降

### 14.3 LLM 的正确应对策略

**核心思路**: 不是堆数量,而是**增加具体可视化的细节**。

#### 策略 A · 优先扩展未充分描述的维度

检查七维填充表,找到 `provenance: llm_default` 或简陋的维度,**用具体细节填充**:

**原 prompt**:
```
1girl, raiden shogun, maid dress, standing, indoor
```

**扩展后(加具体细节而非同义词)**:
```
1girl, solo, raiden shogun \(genshin impact\),
long purple hair, high ponytail, purple eyes, fair skin,
black maid dress with white lace trim, frilled white apron, white thigh high socks, 
mary jane shoes, silver pocket watch on chest,
standing with hands folded in front, calm expression, slight smile,
elegant mansion dining hall, polished wooden floor, velvet curtains, 
large arched window, afternoon sunlight streaming in, dust particles in light beams,
warm color palette, cinematic composition, anime style, detailed shading
```

**增加的内容有明确可视化信息**:发型细节、服装细节、动作细节、环境道具、光线状态。

#### 策略 B · 引入 §9 画师串提升风格浓度

如果用户希望"更艺术、更有味道",**加画师串**是最有效的方式(见 §9)。

#### 策略 C · 添加流派专属关键词

如果画风没有细节,从 §8 的流派词库选**配套关键词**:

**原**: `..., anime style, detailed shading`

**扩展**: 
```
..., anime style, detailed shading,
(thick coating:1.1), visible brushstrokes, painterly texture,
rich color palette, atmospheric perspective,
commercial illustration quality, magazine aesthetic
```

#### 策略 D · 礼貌拒绝过度扩展

当 prompt 已达到 40+ 有效 tag 时,LLM **应该礼貌拒绝继续扩展**:

**LLM 回应范本**:
> "当前 prompt 已包含 42 个有效细节描述,达到 SDXL 最佳响应区间上限。继续增加可能导致:
> (1) 后续 tag 被模型忽略,
> (2) 有效信息被稀释,画面反而变得模糊,
> (3) 触发 chunk 切分,细节关联丢失。
> 
> **建议改用以下方式提升画面质感**:
> - 对某个已有 tag 加权 (如 `(masterpiece:1.2)`)
> - 在 §9 中选 1-2 个画师串增强风格
> - 升级为 hires fix / upscale 提升分辨率细节
> - 使用 ADetailer 专修面部/手部
> 
> 你希望我采用哪种方式?"

### 14.4 "数量感"与"质量感"的区别

**用户的真实需求通常是"质量感"而非"数量感"**。

当用户说"再多写点"时,背后心理可能是:
- "我觉得画出来不够好看" → 真实需求是**提升质感**
- "我不确定这 prompt 够不够" → 真实需求是**建立信心**
- "我想让画面更丰富" → 真实需求是**视觉细节更多**

LLM 应该**诊断真实需求**,然后给出针对性方案,而不是机械加长。

### 14.5 自检清单

在接到"加长"请求时, LLM 自问:

- [ ] 当前 prompt 有效 tag 数量有多少? (20-40 是甜蜜区)
- [ ] 七维中哪些维度还是简陋的? (先填补这些)
- [ ] 用户是想要"更多"还是想要"更好"? (多数情况是后者)
- [ ] 有没有引入画师串的空间? (提升 10 倍风格感的捷径)
- [ ] 继续加会不会突破 75 token 边界? (如果会,考虑 BREAK 或转向质量提升)

**答完后再决定怎么扩展, 而不是直接开堆**。

---

## §15 · 给 LLM 的最后总结

**你(LLM)在使用这份 Skill 时,记住**:

1. **永远先确认模型家族** — Pony / Illustrious / Animagine / 原生 SDXL 的质量栈完全不同
2. **永远把主体放在前 20 个 token 内** — 这是 SDXL 架构特性,不可违反
3. **权重 0.5-1.6 之间** — 不要叠嵌套,不要超 1.6
4. **根据用户侧重动态排序七要素** — 这是"平庸 vs 专业"的分水岭
5. **具体 > 抽象** — `warm rim light from left` 永远优于 `good lighting`
6. **分辨率必须 SDXL 原生** — 禁止 512x512
7. **负向精简** — SDXL 不需要 SD1.5 时代的长负向
8. **流派关键词查 §8** — 不要凭"感觉"写画风词,查表
9. **用户原话第一优先级** — §13 是最高铁律,高于所有其他规则
10. **画师串是核武器** — §9 能让画面从 60 分跃升到 85+ 分

**输出结构化 DimensionField.values 时,你的填充质量评分标准**:

| 分数 | 特征 |
|-----|------|
| 90+ | 根据用户侧重精准调序 + 高级权重技巧 + 流派精确 + 自然语言混合 + 画师串 |
| 75-89 | 默认排序正确 + 流派词准确 + 质量栈匹配模型家族 |
| 60-74 | tag 语法正确 + 分辨率合法 + 无反模式 |
| < 60 | 违反 §11 任一反模式,立即重写 |

**目标**: 每次输出至少达到 75 分,理想状态达到 85+。

---

## 附录 A · 快速查询表

### 模型家族 → 质量栈一键映射

```
Pony V6        → score_9, score_8_up, score_7_up, source_anime
Illustrious    → masterpiece, best quality, absurdres
NoobAI         → masterpiece, best quality, absurdres
Animagine XL   → masterpiece, best quality, 1girl/1boy, absurdres
NovelAI Anime  → masterpiece, best quality, very aesthetic, absurdres
SDXL 基础      → masterpiece, best quality, high resolution
```

### 分辨率快查

```
正方形        1024 × 1024
人像(常用)   832 × 1216
人像(极端)   768 × 1344
横幅(常用)   1216 × 832
横幅(宽)     1344 × 768
```

### 参数默认值

```
Sampler     DPM++ 2M Karras
Steps       30-32
CFG         6.5
Clip Skip   2
VAE         SDXL 原生 VAE
```

---

**版本历史**
- v1.0 (2026-04-18) · 首次撰写,基于 2026 年社区共识
- v1.1 (2026-04-18) · 补丁 PATCH-01 至 PATCH-05
  - PATCH-01: BREAK 反模式(同维度内部切断)与决策树
  - PATCH-02: 新增 §13 用户原话优先级铁律
  - PATCH-03: 扩展 §7 "画崩"古神禁忌 + 手部专项 + 完整反崩负向包
  - PATCH-04: 新增 §14 应对"多写点"请求的优雅处理
  - PATCH-05: 新增 §9 画师串(Artist Chain)章节
- 下次更新触发: 新 SDXL 变体模型出现(如 SDXL 3.0) / LLM 输出质量普遍低于 75 分 / 新流派关键词需补充

**验证状态** (待真实 ComfyUI 环境验证)
- [ ] 配方 A 跑通验证(Pony 派 + 雷电将军 LoRA)
- [ ] 配方 B 跑通验证(Illustrious 派)
- [ ] 配方 C 跑通验证(动态姿态)
- [ ] 配方 D 跑通验证(油画厚涂)
- [ ] 配方 E 跑通验证(水彩)

**贡献**: 用户验证配方跑通后,请在本文件末尾 `验证状态` 区打勾,并把验证生成的图片 metadata (seed、完整 prompt) 附加到 `backend/app/skills/core/verified_recipes/sdxl_family_base/` 目录。
