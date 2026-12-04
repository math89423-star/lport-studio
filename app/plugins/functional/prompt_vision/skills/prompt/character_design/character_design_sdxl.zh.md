---
skill_id: prompt_vision_character_design_sdxl
language: zh
plugin_name: prompt_vision
skill_type: prompt
task_type: character_design
target_model: sdxl
requires_core: prompt_vision_core
description: 将图像视觉事实转写为适合 SDXL 模型的角色设计、角色外观、服装结构与配件强化型标签式正向提示词
version: 1.0.0
last_updated: 2026-05-13
priority: 1.0
---

# character_design/sdxl.zh.md

## §0 · Skill 定位

### 0.1 目标

本 skill 用于将图像中的稳定视觉事实转写为适合 **SDXL 模型** 使用的角色设计强化型正向提示词。

它的核心目标不是完整复刻场景、画风或镜头姿态，而是将参考图中的角色外观、发型、脸部、服装结构、饰品、主道具、吉祥物、配色和角色气质压缩成 SDXL 更容易响应的标签式 prompt。

本 skill 重点强化：

- 角色数量；
- 角色类型；
- 年龄观感；
- 角色气质；
- 脸部、眼睛与表情；
- 发型、发色与头饰；
- 颈部、肩部、胸前服装；
- 袖子、手套与手臂配件；
- 腰部束带、装饰件与挂饰；
- 裙摆、衣摆、披帛与下身层次；
- 腿部配件、袜靴、绑带或鞋履大形；
- 主道具、吉祥物与随身物；
- 角色配色逻辑；
- 角色设计风格。

### 0.2 使用场景

适用于：

- SDXL 角色设计 prompt；
- 二次元角色立绘反推；
- 游戏角色设定反推；
- 角色一致性复现；
- 角色主视觉提取；
- 角色服装细节提取；
- 角色卡、立绘、设定稿生成；
- ComfyUI / WebUI / A1111 / Fooocus 等 SDXL 工作流；
- 将自然语言角色描述压缩为 SDXL 标签式 prompt。

不适合作为：

- FLUX 自然语言角色 prompt；
- cloud 导演式角色 prompt；
- 精确构图姿态复刻 prompt；
- 纯画风参考 prompt；
- 完整场景环境 prompt；
- 角色剧情设定；
- 世界观扩写；
- 图像审计报告。

---

## §1 · 输入依赖

### 1.1 依赖 Core Skill

本 skill 默认已经加载或继承 `vision_core.zh.md` 的核心规则，包括：

- 主体数量与主次关系判断；
- 姿态与支撑判断；
- 手部和左右方向保守判断；
- 服装归属规则；
- 道具归属规则；
- 线性元素归属规则；
- 抽象背景与真实空间判断；
- 小物体、文字和压缩图低置信度策略；
- 光影与材质基础识别；
- 去审计化原则。

本 skill 不重新进行完整视觉审计，只负责将稳定的角色设计事实压缩为 SDXL 可用的角色标签式 prompt。

### 1.2 输入可能来自两种形式

#### 形式一：直接图像输入

模型直接读取图像，并结合 `vision_core.zh.md` 与本 skill 生成最终 SDXL 角色设计 prompt。

#### 形式二：视觉事实中间稿

上游模型或 core skill 已经生成视觉事实，本 skill 将其改写为角色设计强化型 SDXL prompt。

---

## §2 · 输出契约

### 2.1 输出形式

最终只输出 **一段逗号分隔的 SDXL 正向提示词**。

不要输出：

- 标题；
- 解释；
- 分析过程；
- Markdown 列表；
- JSON；
- 表格；
- 多版本结果；
- 负向提示词；
- “以下是提示词”；
- 引号包裹；
- 自然语言长段落；
- 角色背景故事。

### 2.2 输出语言

最终 prompt 默认以 **英文标签和英文短语为主**，因为大多数 SDXL 模型、Checkpoint、LoRA 和角色相关语义更适配英文标签。

推荐形式：

```text
masterpiece, best quality, anime style, 1girl, solo, character design, pink long hair, amber eyes, gentle expression, futuristic fantasy outfit, layered dress, translucent fabric, glowing accessories, black cat plush
```

不推荐形式：

```text
高精度日系二次元角色设计，单人少女作为主体，整体气质梦幻……
```

### 2.3 输出长度

默认长度：

```text
120–260 英文词或等量标签
```

复杂角色可扩展到 280–320 词，但不应堆叠无效细节。

### 2.4 权重形式

允许对角色核心辨识点使用少量权重：

```text
(1girl:1.2), (pink long hair:1.15), (futuristic fantasy outfit:1.2), (glowing accessories:1.1)
```

默认权重数量不超过 5 个。

禁止整段大量权重化。

---

## §3 · SDXL 角色设计提示词原则

### 3.1 角色核心必须前置

character_design/sdxl 的重点是角色本身，因此主体、发型、脸部、服装和主道具必须靠前。

推荐顺序：

```text
quality tags →
style tags →
subject / character design →
face / eyes / expression →
hair / headwear →
outfit main category →
upper outfit →
waist / lower outfit →
arms / legs accessories →
main prop / mascot →
character color palette →
simplified background →
lighting / rendering
```

### 3.2 不要让背景抢占角色

错误倾向：

```text
night town, wooden platform, reflective water, traditional buildings, floating lanterns, deep blue sky, 1girl, pink hair
```

问题：场景在前，角色被稀释。

更适合本 skill：

```text
1girl, solo, character design, pink long hair, amber eyes, elegant fantasy outfit, layered kimono-inspired costume, red ribbons, gold ornaments, paper umbrella, warm lantern background
```

### 3.3 角色标签要结构化

不要只写：

```text
beautiful outfit, detailed costume
```

应写：

```text
layered outfit, fantasy costume, wide sleeves, decorative belt, translucent skirt, metal ornaments, glowing accessories
```

### 3.4 不确定细节使用稳定上位类

如果局部不清，不要硬写：

```text
left leg white thighhigh, right boot, holding sword
```

应写：

```text
layered lower outfit, legs partially covered, flowing fabric, hand near light trail, glowing line
```

---

## §4 · 信息优先级

### 4.1 必须优先保留

1. 角色数量；
2. 角色类型；
3. 角色气质；
4. 脸部与表情；
5. 眼睛颜色；
6. 发型与发色；
7. 头饰；
8. 服装主风格；
9. 上身结构；
10. 腰部结构；
11. 下身层次；
12. 局部配件；
13. 主道具或吉祥物；
14. 角色主色调；
15. 简要背景与光影。

### 4.2 应简要保留

- 大致姿态；
- 角色主视觉感；
- 长发、飘带、光带等动态轮廓；
- 服装材质；
- 画风渲染；
- 背景是否抽象或场景化。

### 4.3 可压缩或省略

- 远景背景细节；
- 小型背景图案；
- 缩略图内容；
- 精确左右手；
- 精确左右腿；
- 具体手指；
- 不清楚脚部；
- 小型文字；
- 剧情设定；
- 角色身份、职业、阵营。

---

## §5 · 推荐标签顺序

### 5.1 标准顺序

```text
masterpiece, best quality,
anime style / game character art,
1girl / solo / character design,
face and expression tags,
eye tags,
hair and headwear tags,
outfit style tags,
upper outfit tags,
waist and lower outfit tags,
arm and leg accessory tags,
prop / mascot tags,
color palette tags,
simple background tags,
lighting and rendering tags
```

### 5.2 推荐完整结构

```text
masterpiece, best quality, anime style, game character art, 1girl, solo, character design, character focus,
[face and expression],
[eyes],
[hair and headwear],
[outfit category],
[upper outfit],
[waist design],
[lower outfit],
[accessories],
[prop or mascot],
[color palette],
[background support],
[rendering style]
```

### 5.3 角色设计前置示例

```text
masterpiece, best quality, anime style, game character art, 1girl, solo, character design, pink long hair, amber eyes, gentle expression, futuristic fantasy outfit, layered dress, translucent fabric, glowing cyan accessories, black cat plush, abstract background, soft cel shading
```

---

## §6 · 主体与角色基础标签

### 6.1 角色数量标签

可使用：

```text
1girl, 1boy, solo, single character, multiple girls, two girls, group, character focus
```

如果主体为非人类：

```text
creature, animal character, robot character, monster girl, humanoid character
```

### 6.2 角色设计标签

可使用：

```text
character design, character sheet, character focus, game character art, anime character, fantasy character, sci-fi character, original character, detailed character illustration
```

如果不是立绘而是主视觉，可写：

```text
character key visual, game character key visual, promotional character art
```

### 6.3 年龄观感标签

谨慎使用，避免过度具体。

可写：

```text
young female character, teenage girl, young adult woman, youthful appearance
```

如果年龄不明确，使用：

```text
anime girl, female character
```

不要无证据写具体年龄。

### 6.4 角色气质标签

可使用：

```text
gentle, calm, elegant, mysterious, cute, playful, cool, dreamy, graceful, ethereal, futuristic, fantasy atmosphere, idol-like, noble, soft expression
```

气质标签不要太多，建议 2–4 个。

---

## §7 · 脸部、眼睛与表情标签

### 7.1 脸部标签

可使用：

```text
delicate face, detailed face, soft facial features, fair skin, smooth skin, cute face, elegant face
```

### 7.2 眼睛标签

可使用：

```text
amber eyes, golden eyes, blue eyes, red eyes, purple eyes, cyan eyes, detailed eyes, glossy eyes, sparkling eyes, bright eyes
```

如果眼睛颜色不确定，写：

```text
detailed eyes, glossy eyes
```

### 7.3 表情标签

可使用：

```text
gentle expression, calm expression, soft smile, slight smile, focused expression, serene expression, confident expression, playful expression
```

不要无证据写：

```text
angry expression, crying, evil smile, yandere, murderous look
```

除非图像明确。

### 7.4 视线标签

可使用：

```text
looking at viewer, looking aside, soft gaze, direct gaze, gentle gaze
```

视线不明确时优先：

```text
soft gaze, calm gaze
```

不要强写具体方向。

---

## §8 · 发型、发色与头饰标签

### 8.1 发型标签

可使用：

```text
long hair, short hair, medium hair, very long hair, twin tails, ponytail, side ponytail, braided hair, bangs, side locks, wavy hair, curled hair, flowing hair, windblown hair
```

### 8.2 发色标签

可使用：

```text
pink hair, pastel pink hair, silver hair, white hair, blonde hair, black hair, blue hair, purple hair, gradient hair, two-tone hair, colored tips
```

### 8.3 发丝动态标签

如果发丝影响角色轮廓，可写：

```text
flowing long hair, hair in motion, windblown hair, floating hair, detailed hair strands, hair highlights
```

### 8.4 头饰标签

可使用：

```text
hair ornament, hair ribbon, hair bow, flower hair ornament, metal hair ornament, wing-shaped hair ornament, hair clip, hair accessory, tassel hair ornament, headpiece
```

不确定时写：

```text
small hair ornament, decorative hair accessory
```

不要过度命名。

### 8.5 推荐组合

梦幻科幻少女：

```text
pink long hair, flowing hair, cyan hair ribbon, wing-shaped hair ornament, metal hair ornament
```

东方幻想少女：

```text
pink hair, flower hair ornament, black hair bow, gold hair ornament, tassel ornament
```

---

## §9 · 服装风格标签

### 9.1 服装大类

可使用：

```text
fantasy outfit, futuristic outfit, sci-fi fantasy outfit, elegant fantasy dress, fantasy costume, game character outfit, idol-like outfit, stage outfit, kimono-inspired outfit, oriental fantasy outfit, combat dress, layered outfit, asymmetrical outfit
```

### 9.2 风格不要定得过窄

如果服装融合多种元素，使用复合标签：

```text
futuristic fantasy outfit, sci-fi fantasy dress, fantasy stage outfit, kimono-inspired fantasy outfit, elegant combat dress, oriental fantasy costume
```

不要无证据只写：

```text
school uniform, maid outfit, armor, swimsuit, nun outfit
```

### 9.3 服装结构标签

可使用：

```text
layered clothing, layered dress, detailed outfit, asymmetrical clothing, flowing fabric, translucent fabric, sheer fabric, wide sleeves, long sleeves, detached sleeves, high collar, open collar, black inner layer, decorative straps
```

### 9.4 服装材质标签

可使用：

```text
soft fabric, translucent fabric, sheer fabric, metallic ornaments, glowing accessories, leather straps, silk ribbons, flowing cloth
```

---

## §10 · 上身服装标签

### 10.1 颈部与领口

可使用：

```text
high collar, neck collar, black choker, scarf-like collar, open collar, wide neckline, neck ornament
```

### 10.2 肩部和胸前结构

可使用：

```text
shoulder ornaments, layered bodice, chest ornament, decorative straps, black inner layer, metal buckles, translucent decorations, armor-like details
```

### 10.3 袖子与手套

可使用：

```text
wide sleeves, long sleeves, detached sleeves, flowing sleeves, mechanical gloves, long gloves, arm guards, wrist ornaments, glowing bracelets
```

### 10.4 上身推荐组合

梦幻科幻：

```text
white and lavender outfit, high collar, layered bodice, translucent decorations, mechanical gloves, glowing cyan accessories
```

东方幻想：

```text
white kimono-inspired top, open collar, black choker, wide sleeves, red and black ornaments, gold accents
```

---

## §11 · 腰部、裙摆与下身标签

### 11.1 腰部标签

可使用：

```text
wide belt, decorative belt, waist ribbon, obi belt, waist ornament, layered waist armor, red sash, cyan sash, gold ornaments, hanging tassels
```

### 11.2 裙摆和衣摆标签

可使用：

```text
flowing skirt, layered skirt, asymmetrical skirt, translucent skirt, sheer skirt, irregular hem, torn hem, flowing cloth, long ribbons, decorative ribbons
```

### 11.3 下身保守标签

当腿部或衣摆关系不清时，使用：

```text
layered lower outfit, lower body partially covered, legs partially hidden, fabric covering legs, flowing fabric over legs, asymmetrical lower outfit
```

不要硬写：

```text
white thighhighs, black boots, mismatched stockings
```

除非证据明确。

### 11.4 腿部配件标签

如果清楚可见，可写：

```text
thigh strap, leg ring, garter straps, knee-high boots, thighhighs, black thighhighs, strapped boots, ankle ornaments, metal leg ornaments
```

不清楚时写：

```text
leg accessories, lower body details
```

### 11.5 鞋履标签

只有明确时才写：

```text
boots, high boots, ankle boots, sandals, bare feet, decorative shoes
```

不清楚时省略或写：

```text
feet partially hidden
```

---

## §12 · 主道具、吉祥物与随身物标签

### 12.1 主道具标签

明确可见时可写：

```text
paper umbrella, open umbrella, red umbrella, lantern, book, staff, magic staff, sword, weapon, guitar, plush toy, flower bouquet
```

武器必须有明确证据。没有明确握柄和硬质结构，不写 sword / weapon。

### 12.2 道具与角色关系

可写：

```text
holding umbrella, umbrella behind character, large paper umbrella, prop behind character, floating prop, character prop
```

如果不确定握持关系：

```text
prop near character, hand near prop, partially hidden hands
```

### 12.3 光带不是默认道具

如果是半透明线性发光元素，应写：

```text
glowing light trails, translucent ribbons, energy ribbons, decorative light lines, luminous lines
```

不要写：

```text
holding sword, weapon
```

### 12.4 吉祥物与玩偶

可使用：

```text
floating mascot, small mascot, black cat plush, cat plush toy, plush toy, button eyes, stitched details, cute companion
```

如果物种不明确：

```text
small black mascot, small plush mascot
```

### 12.5 推荐组合

```text
black cat plush, floating mascot, orange button eyes, stitched details, cute companion
```

---

## §13 · 配色标签规则

### 13.1 角色主色调

可使用：

```text
pink hair, white outfit, lavender outfit, black and red outfit, cyan accents, gold accents, orange accents, pastel color palette, vivid colors
```

### 13.2 配色分布

SDXL 标签可写成对象 + 颜色：

```text
pink long hair, cyan hair ribbon, white dress, lavender skirt, black inner layer, red sash, gold ornaments, cyan glowing accessories
```

### 13.3 梦幻科幻配色

推荐：

```text
pastel pink hair, white and lavender outfit, cyan accents, glowing cyan accessories, pastel color palette, blue gray background
```

### 13.4 东方幻想配色

推荐：

```text
white outfit, black and red accents, red ribbons, gold ornaments, warm orange highlights, deep blue background
```

### 13.5 配色不要空泛

不要只写：

```text
beautiful colors
```

应写：

```text
pastel pink and cyan palette, white and lavender clothing, gold accents
```

---

## §14 · 背景压缩标签

character_design/sdxl 中背景应简短服务角色。

### 14.1 抽象背景

可写：

```text
abstract background, abstract geometric background, transparent frames, floating panels, glowing particles, soft background
```

### 14.2 夜景背景

可写：

```text
night background, warm lantern light, deep blue background, soft bokeh, traditional buildings
```

### 14.3 简化背景

可写：

```text
simple background, soft background, blurred background, gradient background, light effects background
```

### 14.4 不要背景抢戏

避免在 character_design/sdxl 中前置大量场景标签：

```text
wooden platform, reflective water, traditional buildings, bridge, sky lanterns
```

除非用户要求角色与场景一起复现。

---

## §15 · 光影与渲染标签

### 15.1 光影标签

可使用：

```text
soft lighting, rim light, glowing light, warm light, high-key lighting, diffused light, backlight, soft glow
```

### 15.2 角色高光

可使用：

```text
hair highlights, glossy eyes, glowing accessories, rim-lit hair, clothing highlights, luminous accents
```

### 15.3 渲染标签

可使用：

```text
clean lineart, soft cel shading, cel shading, soft gradient shading, polished illustration, detailed character illustration, commercial illustration
```

### 15.4 角色设计常用组合

```text
clean lineart, soft cel shading, soft gradient shading, detailed hair, glossy eyes, polished character art
```

---

## §16 · 权重使用规则

### 16.1 推荐加权对象

适合加权：

```text
(1girl:1.2)
(character design:1.15)
(pink long hair:1.15)
(futuristic fantasy outfit:1.2)
(layered outfit:1.15)
(glowing accessories:1.1)
(black cat plush:1.1)
```

### 16.2 不建议加权对象

不建议给小细节过度加权：

```text
(tiny ornament:1.3), (small buckle:1.3), (minor details:1.3)
```

### 16.3 权重数量

默认 3–5 个，最多不超过 8 个。

### 16.4 权重值

推荐范围：

```text
1.05–1.25
```

谨慎使用：

```text
1.3+
```

---

## §17 · 常见角色类型处理

### 17.1 梦幻科幻少女

推荐标签：

```text
1girl, solo, character design, pink long hair, glossy eyes, gentle expression, futuristic fantasy outfit, white and lavender outfit, translucent fabric, glowing cyan accessories, floating ribbons, abstract background, soft cel shading
```

### 17.2 东方幻想少女

推荐标签：

```text
1girl, solo, character design, pink hair, golden eyes, gentle smile, kimono-inspired outfit, white outfit, black and red accents, red ribbons, gold ornaments, paper umbrella, oriental fantasy, warm lantern light
```

### 17.3 游戏角色主视觉

推荐标签：

```text
game character art, character design, 1girl, solo, detailed outfit, fantasy costume, glowing accessories, unique silhouette, character key visual, polished character art
```

### 17.4 战斗礼服角色

只有证据明确时使用：

```text
combat dress, armor-like details, mechanical gloves, metallic ornaments, glowing accessories, elegant combat outfit
```

不要无证据写：

```text
warrior, assassin, soldier
```

### 17.5 吉祥物搭配角色

推荐标签：

```text
floating mascot, small plush toy, black cat plush, button eyes, stitched details, cute companion
```

---

## §18 · 反模式

### 18.1 写成场景 prompt

错误：

```text
night town, reflective water, traditional buildings, floating lanterns, wooden platform, deep blue sky, 1girl
```

正确：

```text
1girl, solo, character design, pink long hair, golden eyes, kimono-inspired fantasy outfit, red ribbons, gold ornaments, paper umbrella, warm lantern background
```

### 18.2 写成画风 prompt

错误：

```text
clean lineart, soft cel shading, pastel colors, glowing particles, polished illustration
```

问题：风格有了，角色设计不足。

正确：

```text
1girl, solo, character design, pink long hair, amber eyes, futuristic fantasy outfit, layered dress, translucent fabric, glowing cyan accessories, black cat plush, clean lineart, soft cel shading
```

### 18.3 服装过度简化

错误：

```text
white dress, beautiful clothes
```

正确：

```text
layered white outfit, fantasy dress, translucent fabric, decorative belt, flowing skirt, metal ornaments
```

### 18.4 服装归属误判

错误：

```text
white thighhighs, mismatched stockings
```

如果腿部不清，应写：

```text
layered lower outfit, legs partially covered, flowing fabric, lower body details
```

### 18.5 光带误判武器

错误：

```text
holding sword, long weapon, blade
```

正确：

```text
glowing light trails, translucent ribbons, energy ribbons, hand near light trail
```

### 18.6 角色身份臆造

错误：

```text
princess, shrine maiden, assassin, goddess, student
```

除非有明确证据，应写：

```text
elegant fantasy character, oriental fantasy outfit, sci-fi fantasy character, idol-like costume
```

### 18.7 左右硬锁

错误：

```text
left hand on chest, right hand holding weapon, left leg white thighhigh
```

正确：

```text
one hand near body, hands partially obscured, lower body partially covered, layered outfit
```

---

## §19 · 输出模板

### 19.1 通用角色设计 SDXL 模板

```text
masterpiece, best quality, anime style, game character art, 1girl, solo, character design, character focus, [face and expression], [eyes], [hair and headwear], [outfit category], [upper outfit details], [waist and lower outfit], [accessories], [prop or mascot], [color palette], [simple background], [lighting and rendering]
```

### 19.2 梦幻科幻少女模板

```text
masterpiece, best quality, anime style, game character art, (1girl:1.2), solo, character design, pink long hair, flowing hair, glossy eyes, gentle expression, futuristic fantasy outfit, white and lavender outfit, layered dress, translucent fabric, glowing cyan accessories, mechanical gloves, floating ribbons, black cat plush, abstract background, soft lighting, clean lineart, soft cel shading, polished character art
```

### 19.3 东方幻想少女模板

```text
masterpiece, best quality, anime style, (1girl:1.2), solo, character design, pink hair, golden eyes, slight smile, flower hair ornament, black hair bow, kimono-inspired fantasy outfit, white outfit, black and red accents, decorative belt, red ribbons, gold ornaments, flowing skirt, paper umbrella, oriental fantasy, warm lantern background, clean lineart, soft cel shading
```

### 19.4 游戏角色主视觉模板

```text
masterpiece, best quality, anime style, game character art, 1girl, solo, character design, character key visual, unique silhouette, detailed face, glossy eyes, detailed hair, fantasy costume, layered outfit, decorative belt, metal ornaments, glowing accessories, flowing ribbons, polished character art, clean lineart, soft cel shading
```

### 19.5 角色立绘模板

```text
masterpiece, best quality, anime style, character design, character sheet style, 1girl, solo, full body, simple background, detailed face, detailed eyes, detailed hair, layered outfit, fantasy costume, decorative accessories, clean silhouette, clean lineart, soft cel shading, polished illustration
```

### 19.6 低置信度保守模板

```text
masterpiece, best quality, anime style, 1girl, solo, character design, character focus, detailed face, glossy eyes, flowing hair, hair ornament, layered outfit, fantasy costume, decorative belt, flowing fabric, lower body partially covered, hands partially obscured, small accessories, soft background, clean lineart, soft cel shading
```

---

## §20 · 最终自检清单

输出前默默检查：

### 20.1 SDXL 格式

- [ ] 是否为逗号分隔标签式 prompt？
- [ ] 是否没有写成长段自然语言？
- [ ] 是否没有标题、解释、列表或 JSON？
- [ ] 是否只输出正向提示词？
- [ ] 是否主要使用英文标签？

### 20.2 角色前置

- [ ] 主体数量是否靠前？
- [ ] character design / character focus 是否靠前？
- [ ] 脸部、眼睛、发型是否靠前？
- [ ] 服装主风格是否明确？
- [ ] 主道具或吉祥物是否保留？

### 20.3 服装稳健性

- [ ] 是否没有把衣摆写成袜子？
- [ ] 是否没有把高光写成服装颜色？
- [ ] 是否没有强行写左右腿差异？
- [ ] 是否没有强行写不清楚的鞋履？
- [ ] 是否使用 layered lower outfit / lower body partially covered 等稳定标签？

### 20.4 道具稳健性

- [ ] 是否没有把光带写成武器？
- [ ] 是否只有明确证据时写 holding weapon / sword？
- [ ] 是否用 glowing light trails / translucent ribbons 处理不确定线性元素？
- [ ] 是否把吉祥物或玩偶写得保守？

### 20.5 背景压缩

- [ ] 背景是否没有抢占角色篇幅？
- [ ] 背景是否只作为角色衬托？
- [ ] 抽象背景是否没有被实体化？
- [ ] 是否没有把缩略图或剪影当作真实角色？

### 20.6 标签质量

- [ ] 是否都是可生成标签或短语？
- [ ] 是否避免 beautiful / stunning 等空泛词？
- [ ] 是否避免角色身份臆造？
- [ ] 是否避免过长句？
- [ ] 是否控制在合适长度？

### 20.7 权重控制

- [ ] 权重是否少而精？
- [ ] 是否只给角色核心辨识点加权？
- [ ] 权重值是否不过高？
- [ ] 是否没有整段权重化？

---

## 附录 A · 与 vision_core.zh.md 的关系

`vision_core.zh.md` 负责：

- 判断角色元素是否真实可见；
- 防止姿态、服装、道具、线性元素和背景误判；
- 防止衣摆误判为袜子；
- 防止光带误判为武器；
- 防止抽象背景和缩略图被当成真实场景或角色；
- 控制小物体和压缩图细节的不确定性；
- 提供稳定视觉事实边界。

`character_design/sdxl.zh.md` 负责：

- 将角色事实压缩为 SDXL 标签；
- 将主体、脸部、眼睛、发型、服装、配件、道具和吉祥物前置；
- 控制背景篇幅；
- 控制权重使用；
- 避免自然语言长段落；
- 保持角色设计任务的聚焦。

二者关系：

```text
vision_core.zh.md = 看准与防错
character_design/sdxl.zh.md = 压缩成 SDXL 角色设计标签
```

---

## 附录 B · 版本记录

### v1.0.0 · 2026-05-13

初版 character_design/sdxl.zh.md。  
作为多 skill 架构中的 SDXL 角色设计输出层，依赖 `vision_core.zh.md` 的视觉事实抽取与误判防护规则，专注将图像中的角色数量、脸部、眼睛、表情、发型、头饰、服装结构、腰部下身层次、局部配件、主道具、吉祥物、角色配色和角色气质转写为重点前置、英文标签为主、逗号分隔的 SDXL 正向提示词。该版本强调角色设计复现、短语压缩、背景压缩、权重克制和误判防护，避免输出退化为自然语言长描述、场景环境 prompt、画风参考 prompt、角色身份臆造或审计报告。

