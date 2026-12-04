# AI 绘画提示词工艺与创作技法

> 二次元 Anime 插画专精。交叉验证于 2025–2026，来源标注各节。
> 此文档供 Agent 按需检索，不塞入 system prompt。
>
> **架构原则**: Agent 的知识用于理解用户意图、解析提示词结构、给出建议。
> 实际创作操作 (换装/换背景/改构图/风格迁移) 走插件工具链，Agent 不凭空编造结果。

---

## §1 提示词分层解剖

### 通用结构 (所有模型族)

```
[质量词] → [人数标签] → [角色身份] → [外观描述] → [服装] → [姿态/表情] → [场景/环境] → [画师/风格锚] → [构图/光影/氛围]
```

**为什么要按这个顺序**: 模型逐 token 生成，前面的词权重最高。质量词/人数先锚定基础，角色紧随其后，画师/风格靠后避免覆盖角色身份。

### 各层详解

| 层 | 作用 | 示例 |
|----|------|------|
| 质量词 | 触发模型高质输出通道 | `masterpiece, best quality` |
| 人数 | 锚定主体数量 | `1girl`, `2girls`, `solo` |
| 角色身份 | 锁定角色外观 | `hatsune miku`, `the herta (honkai: star rail)` |
| 外观描述 | 头发/眼睛/体型 | `long blue hair, purple eyes, slim` |
| 服装 | 上衣/下装/鞋/饰品 | `school uniform, pleated skirt, knee-high socks` |
| 姿态/表情 | 动作+情绪 | `standing, looking at viewer, smile` |
| 场景/环境 | 背景+氛围 | `cherry blossoms, classroom, sunset` |
| 画师锚 | 风格方向 | `@kantoku` (Anima), `by kantoku` (Pony) |
| 构图/光影 | 镜头+光线 | `cinematic lighting, depth of field, close-up` |

> **来源**: [Apatero Booru Tags Guide 2025](https://apatero.com/blog/what-are-booru-tags-complete-guide-2025), [Tech Tactician SDXL Anime Guide](https://techtactician.com/booru-style-tagging-sdxl-anime-prompts-guide/)

---

## §2 各模型族提示词格式

### Anima 族 (CircleStone Labs, Qwen3 文本编码器)

```
[质量词] [人数] [角色token] [外观绑定句(必须!!!)] [系列token] @[画师anima_token] [自然语言≥2句]
```

**示例**:
```
masterpiece, best quality, score_7, safe, 1girl, the herta (honkai: star rail),
long brown hair, purple eyes, large black hat, black and purple dress,
honkai: star rail, @kantoku,
A girl with long brown hair stands in a grand library hall, soft golden light
streaming through tall windows, dust motes floating in the air, cinematic composition.
```

**关键规则**:
- 画师 **必须** `@` 前缀 (不加则风格权重极低)
- 角色 token 后 **必须紧跟** 外观绑定句 (Anima 仅靠角色名无法稳定锁定外观)
- 小写**空格**分隔，非下划线
- 自然语言至少 2 句，短 prompt 出意外结果
- 权重语法 `(word:2.0)` 有效但需要比 SDXL 更高值 (2.0–3.0)
- 多画师混搭不稳定 (Qwen3 因果注意力导致 token 向量偏移)
- 负向词建议不加或极少

> **来源**: [HF Anima README](https://huggingface.co/circlestone-labs/Anima), [Anima Prompt Guide (Civitai)](https://civitai.com/models/2634754/anima-prompt-structure-and-wildcard-workflow), [Gigazine Review](https://wbgsv0a.gigazine.net/gsc_news/en/20260515-anima-image-generation-ai/)

### SDXL 1.0 Base

```
[质量词] [人数] [自然语言描述] [Danbooru标签] [画师] [构图/光影]
```

**示例**:
```
masterpiece, best quality, 1girl, a young woman with flowing silver hair standing
on a rooftop at sunset, city skyline in background, long hair, silver hair,
wind blown hair, looking at viewer, cinematic lighting, depth of field
```

**关键规则**:
- 自然语言 + 标签 **混合** (SDXL 偏好自然语言)
- 逗号分隔
- 画师格式: **裸标签** `kantoku` (非 `@kantoku` 非 `by kantoku`)
- 质量词 `masterpiece, best quality` 即可
- CLIP Skip = 1

### Pony Diffusion V6/V7

```
score_9, score_8_up, score_7_up, source_anime, [人数], [角色], [外观], [服装], [姿态], [场景], [画师], [风格标签]
```

**示例**:
```
score_9, score_8_up, score_7_up, source_anime, 1girl, solo, long hair, blonde hair,
blue eyes, school uniform, serafuku, standing, looking at viewer, smile,
outdoors, cherry blossoms, detailed background, by kantoku
```

**关键规则**:
- **质量词**: `score_9, score_8_up, score_7_up` (最少 3 个，只用 `score_9` 效果极弱)
- **来源标签** (紧跟质量词): `source_anime` / `source_furry` / `source_cartoon` / `source_pony`
- **分级标签**: `safe` / `sensitive`（公开安全内容）
- 画师格式: `by 画师名`
- 负向词通常不需要
- Pony V6+ 不支持画师名 (训练时移除了画师数据)
- CLIP Skip = **2** (强制)

> **来源**: [SeaArt Pony Guide](https://www.seaart.ai/zhCN/articleDetail/cs60u1te878c738ddq7g), [Pony V6 Official](https://huggingface.co/LyliaEngine/Pony_Diffusion_V6_XL)

### Illustrious / NoobAI (Epsilon)

```
masterpiece, best quality, amazing quality, 1girl, [角色], [外观], [服装], [姿态], [表情], [场景], [构图], absurdres, highres
```

**示例**:
```
masterpiece, best quality, amazing quality, 1girl, hatsune_miku, vocaloid,
long hair, twintails, aqua hair, aqua eyes, smile, school uniform, standing,
outdoors, cherry blossoms, upper body, depth of field
```

**关键规则**:
- 严格 Danbooru **下划线** 标签格式
- 质量词: `masterpiece, best quality, amazing quality`
- 画师格式: **裸标签**
- 对标签极其敏感 — 只生成你明确 tag 的内容
- CLIP Skip = 2
- 负向词: `lowres, bad quality, worst quality, bad hands, bad anatomy, sketch, jpeg artifacts, ugly, blurry, watermark`

### Animagine XL 4.0

```
1girl/1boy/1other, [角色], [系列], [分级], [画师(前中部)], [细节], [质量词(末尾!!!)] 
```

**示例**:
```
1girl, hatsune miku, vocaloid, safe, ciloranko, long hair, twintails, aqua hair,
smile, school uniform, standing, cherry blossoms, masterpiece, high score,
great score, absurdres
```

**关键规则**:
- **首标签**: 必须是 `1girl`/`1boy`/`1other`
- **质量词在末尾** (放开头会破坏画师标签，2025-02 官方勘误)
- 分级标签: `safe` / `sensitive`（公开安全内容）
- 年份标签: `year 2025` 可控制时代画风
- 画师格式: **裸标签**，放在前中部，禁止放末尾
- 标签格式: Danbooru **逗号分隔**，全小写

> **来源**: [Cagliostro Lab Guide](https://cagliostrolab.net/posts/optimizing-animagine-xl-40-in-depth-guideline-and-update)

### Flux.1

```
This is a digital highly detailed anime-style illustration of [主体]. [自然语言场景描述]. [光影]. [氛围].
```

**示例**:
```
This is a digital highly detailed anime-style illustration of a girl with silver
hair standing in a moonlit garden. Fireflies dance around her as she gazes at
the starry sky. Soft blue ambient lighting, magical atmosphere, detailed background.
```

**关键规则**:
- **自然语言为主**，非标签堆砌
- 推荐以 "This is a digital highly detailed anime-style illustration..." 起头
- CFG 3.5 (二次元甜点)
- LoRA 权重 0.5–1.3
- 不兼容 SDXL 标签格式

> **来源**: Civitai Flux Anime 模型页, [AniFlux](https://civitai.com/models/1416723/aniflux)

---

## §3 提示词修改技法

### 换装 (Outfit Change)

**思路**: 锁定角色身份 + 外观锚，只改服装描述。

| 场景 | 用户说 | Agent 建议 |
|------|--------|-----------|
| 换校服→私服 | "把她衣服换成便服" | 保留角色 token + 外观绑定句，替换服装标签: `school uniform → casual clothes, t-shirt, jeans` |
| 换季节 | "换成夏天衣服" | 加 `summer dress, sandals`，去 `coat, scarf` |
| 换风格 | "换成 fantasy 铠甲" | 加 `fantasy armor, cape, sword`，保留下身外观锚 |
| 换颜色 | "衣服改成红色" | 仅改颜色形容词: `blue dress → red dress` |

**关键**: 保持 `character_token + appearance_binding_sentence` 不变，只动 clothing 层。

### 换背景 (Background Change)

**思路**: 锁定前景角色，替换场景/环境标签。

```
角色锚 + 外观描述 (不变) + 新场景标签 + 新光影描述
```

**示例**:
```
# 原始
1girl, school uniform, classroom, fluorescent lighting, daytime

# 改成樱花树下
1girl, school uniform, outdoors, cherry blossom trees, petals falling,
soft spring sunlight, warm golden hour, bokeh background
```

### 换姿态/表情

**思路**: 修改 pose + expression 层。

| 目标 | 替换关键词 |
|------|-----------|
| 坐→站 | `sitting → standing` |
| 正面→侧面 | `looking at viewer → looking to the side, profile` |
| 无表情→微笑 | 加 `smile, closed eyes, happy` |
| 静态→动态 | 加 `dynamic pose, action, wind blown hair, motion lines` |

### 换画师/风格

**思路**: 只换画师 token，其余不变。

```
# Anima
@kantoku → @wlop → @mika pikazo

# Pony  
by kantoku → by wlop

# SDXL/Illustrious
kantoku → wlop → mika_pikazo
```

**注意**: 
- Anima 多画师混搭不稳定 (Qwen3 因果注意力导致 token 向量偏移)
- Pony V6+ 不识别画师名
- 风格迁移前先确认模型族是否支持目标画师

### 权重微调

| 语法 | 效果 | 推荐范围 |
|------|------|---------|
| `(word:1.2)` | 强调 1.2× | 1.1–1.3 (SDXL), 2.0–3.0 (Anima) |
| `(word:0.8)` | 抑制 0.8× | 0.5–0.9 |
| `[word]` | 轻微抑制 | — |
| `((word))` | 每层 1.1× 叠加 | 最多 3 层 |

**Anima 特殊性**: 需要比 SDXL 高得多的权重值 (2.0–3.0) 才有可见效果。

> **来源**: [ComfyUI Inpainting Guide](https://civitai.com/models/1787766/clothes-swap-that-really-works), [CSDN SDXL Prompt Edit](https://blog.csdn.net/weixin_51455837/article/details/150413747)

---

## §4 高级技法

### 构图控制

| 技法 | 提示词 | 效果 |
|------|--------|------|
| 景别 | `close-up`, `upper body`, `full body`, `cowboy shot` | 控制取景范围 |
| 视角 | `from above`, `from below`, `dutch angle`, `wide angle` | 控制镜头位置 |
| 视线 | `looking at viewer`, `looking away`, `looking back`, `over shoulder` | 控制角色视线 |
| 景深 | `depth of field`, `bokeh`, `shallow focus`, `background blur` | 前后景分离 |
| 构图线 | `rule of thirds`, `leading lines`, `symmetrical composition` | 画面结构 |

### 光影控制

| 光型 | 提示词 | 适配场景 |
|------|--------|---------|
| 顺光 | `front lighting, flat lighting` | 清晰展示角色 |
| 侧光 | `side lighting, rim light, edge lighting` | 戏剧感，角色轮廓 |
| 逆光 | `backlight, contre-jour, hair light, silhouette` | 浪漫/忧郁氛围 |
| 顶光 | `overhead lighting, god rays, light shafts` | 神圣/庄严场景 |
| 环境光 | `ambient lighting, soft diffused light, golden hour` | 自然温馨感 |
| 霓虹 | `neon lighting, cyberpunk glow, colored reflections` | 赛博朋克/夜景 |
| 体积光 | `volumetric lighting, dust motes, light beams, fog` | 电影感/梦幻 |

### 色彩控制

| 调性 | 提示词 | 情感 |
|------|--------|------|
| 暖色调 | `warm color palette, golden tones, amber, coral` | 温暖/怀旧/浪漫 |
| 冷色调 | `cool color palette, teal, cyan, blue shadows` | 忧郁/科技/神秘 |
| 高饱和 | `vibrant colors, saturated, vivid palette` | 活泼/能量 |
| 低饱和 | `muted colors, desaturated, pastel palette` | 柔和/淡雅 |
| 单色 | `monochrome, grayscale, sepia tone` | 严肃/复古 |
| 互补色 | `complementary colors, orange-teal contrast` | 视觉冲击 |

### 风格锚定

| 风格 | 提示词组合 |
|------|-----------|
| 赛璐璐动画 | `cel shading, flat colors, clean outlines, anime coloring` |
| 视觉小说 CG | `visual novel cg, game cg, cinematic lighting, soft shading` |
| 动画截图 | `anime screenshot, anime coloring, 2d, screencap` |
| 轻小说封面 | `light novel illustration, polished, soft gradients, character focus` |
| 水彩风 | `watercolor style, soft edges, paint bleed, wet wash` |
| 厚涂 | `impasto, thick paint, oil painting texture, visible brushstrokes` |
| 线稿 | `lineart, sketch, monochrome, rough lines` |

### 多角色场景

使用**区域提示** (Regional Prompting) 分离角色:
- 每个角色独立 prompt 区域
- 防止属性泄漏 (角色 A 的蓝发染到角色 B)
- 推荐精度: 2 角色 91% vs 单 prompt 68%

> 实际执行走 ComfyUI Regional Prompting 插件，Agent 不直接操作。

> **来源**: [Apatero Regional Prompter Guide 2025](https://apatero.com/blog/regional-prompter-comfyui-complete-guide-2025), [Civitai Couple Focus Workflow](https://civitai.com/models/1874205)

---

## §5 负向词策略

### 通用负向词模板

```
lowres, bad anatomy, bad hands, text, error, missing finger, extra digits,
fewer digits, cropped, worst quality, low quality, signature, watermark,
username, blurry
```

### 各模型族差异化

| 模型族 | 推荐负向词 | 特点 |
|--------|-----------|------|
| **Anima** | **不加或极少** | 负向词敏感，加错可能破坏画师风格 |
| **Pony** | `score_4, score_5, score_6, lowres, bad anatomy` (可选，通常不需要) | 模型自身能力强，最少负向词 |
| **Illustrious/NoobAI** | `worst quality, bad quality, lowres, bad anatomy, bad hands, sketch, jpeg artifacts, ugly, blurry, watermark` | 标签敏感，精确控制 |
| **Animagine** | `lowres, bad anatomy, bad hands, text, error, missing finger, extra digits, fewer digits, cropped, worst quality, low quality, low score, bad score, average score, signature, watermark, username, blurry` | 完整负向词列表 |
| **SDXL 通用** | `blurry, low quality, deformed, bad anatomy, watermark, text` | 简洁即可 |
| **Flux** | `photorealistic, 3d render, realistic skin` (保护二次元) | 少量精准词 |

### 负向词原则

1. **少即是多** — 长列表会"压平"风格。精简到 5–10 个关键词
2. **权重适度** — `(worst quality:1.2)` 足够，过高 (>1.5) 会产生反效果
3. **分类管理**: 技术缺陷 (blurry/artifacts) + 不想要的内容 (text/watermark) + 风格抑制 (photorealistic/3d)
4. Anima 是**特例** — 加负向词可能比不加更差

> **来源**: [Neta Lumina Guide](https://civitai.tech/articles/16274), [Koki'o Illu Guide](http://civitaiarchive.com/tensorhub/models/832585625417977962), [Animagine XL 4.0](https://replicate.com/rocketdigitalai/animagine-xl-4.0/readme)

---

## §6 常见创作场景速查

### 场景 1: 用户要生成新图

```
用户: "帮我生成一张大黑塔在图书馆的图"

Agent 流程:
1. lookup_character("大黑塔") → 获取 anima_character_token + appearance_binding_sentence
2. 确认当前模型族 → 选择对应提示词格式
3. lookup_param_knowledge("光照 构图") → 获取场景建议
4. (可选) 调用创作插件获取意图发散建议
5. 组装提示词 → 输出 ::proposal (如果是 creative 域)
```

### 场景 2: 换装

```
用户: "把她的校服换成和服"

Agent 流程:
1. 保留当前 prompt 的角色层 (token + 外观绑定句)
2. 替换服装层: school uniform → kimono, obi, wooden sandals
3. 可选加场景层: 加 sakura, traditional japanese garden
4. 输出修改后的 prompt
```

### 场景 3: 风格转绘

```
用户: "把这张图改成水彩风格"

Agent 流程:
1. 保留角色/构图描述
2. 添加风格层: watercolor style, soft edges, paint bleed
3. 移除冲突的原有风格标签
4. 提示用户: 风格迁移效果取决于模型能力，建议用 img2img + ControlNet 保持构图
```

### 场景 4: 负向词优化

```
用户: "图片颜色太艳了"

Agent 流程:
1. 建议降低 CFG (通常 7→5 即可)
2. 或添加负向词: (oversaturated:1.3), (high contrast:1.2)
3. 或正向提示词改: vibrant → muted, pastel palette
4. 优先建议改 CFG (最快见效)
```

---

## §7 插件优先架构说明

### 原则

Agent 的职责是**理解用户意图 + 组装提示词 + 给出建议**。以下操作不走 Agent 知识库，走专用插件:

| 操作 | 走什么 |
|------|--------|
| 意图发散 / 创意探索 | 节点化管线插件 (pipeline 域) |
| 实际生成图片 | ComfyUI 执行引擎 |
| 换装/换背景 (精确控制) | ComfyUI Inpainting + ControlNet 插件 |
| 风格迁移 | img2img + ControlNet 插件 |
| 多角色区域提示 | Regional Prompting 插件 |
| 面部修复/手部修复 | FaceDetailer / HandFix 插件 |
| 高清放大 | Hi-res Fix / Upscaler 插件 |

### Agent 的边界

- ✅ 解释用户需求，推荐提示词方案
- ✅ 解释各模型族提示词格式差异
- ✅ 给出 CFG/Steps/采样器建议
- ✅ 诊断生成问题 (过饱和/模糊/崩图) 并给出修复方案
- ❌ 不能替代插件执行图像处理
- ❌ 不能编造"已生成"的结果
- ❌ 不能越过用户确认直接修改参数

---

## §8 快速提示词模板

### Anima 角色生成
```
masterpiece, best quality, score_7, safe, 1girl, [角色token],
[外观绑定句], [系列token], @[画师], [2句场景描述]
```

### SDXL 通用
```
masterpiece, best quality, 1girl, [自然语言角色描述],
[服装标签], [姿态], [场景], [光影], [构图]
```

### Pony 角色生成
```
score_9, score_8_up, score_7_up, source_anime, rating_safe,
1girl, solo, [角色名], [外观], [服装], [姿态], [场景],
by [画师], [风格标签]
```

### Illustrious 角色生成
```
masterpiece, best quality, amazing quality, 1girl, [角色名],
[外观标签], [服装标签], [表情], [场景], [构图],
absurdres, highres
```

---

## §9 云端通用自然语言（Seedream / GPT Image）

> 与 §2 各本地模型族（tag 体系）不同：云端只吃**完整英文自然语言段落**，只拿提示词，不管云端生成参数（size/quality/steps 等留空）。

### 生成（txt2img）：3–6 句英文段落

```
[第1句：主体 + 人数 + 外观 + 服装 + 姿态]
[第2–3句：场景 + 道具 + 空间关系]
[第4句：光影（光源 + 方向 + 色温 + 对人物的效果）]
[第5句：氛围 + 镜头 + 画质收尾]
```

**示例**：

```
A young woman with long silver hair wearing a white summer dress stands in a moonlit
garden filled with stone lanterns and falling petals. Fireflies drift above mossy
paths while distant trees fade into soft mist. Moonlight comes from the upper left,
casting gentle rim light on her hair and soft shadows on the ground. Magical serene
atmosphere, wide cinematic composition, highly detailed anime-style illustration.
```

### 编辑（img2img）：Edit 指令

```
Edit the image: keep [保留的主体/构图], change [目标] to [目标描述].
[场景 + 光影保持一致的要求].
```

### 硬约束

- 禁止：`score_9` / `masterpiece` 开头 / 下划线 tag 堆砌 / `(word:1.3)` 权重 / `BREAK` / `@画师` / 单独负向长串。
- 排他用行内句（`without text, without watermark, without extra fingers`），negative 为空。
- 全英文完整句子；中文先翻英文再组段；具体 > 抽象。
- Seedream 偏审美段落，GPT Image 偏指令+事实（Edit/Keep/Change 优先）；差异只在措辞，不涉及参数。

> **来源**：`src/skills/core/cloud_nl_base.md v1.0`（本节为其检索侧镜像，改 skill 时同步改本节）。
