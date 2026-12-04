---
skill_id: prompt_vision_general_sdxl
language: zh
plugin_name: prompt_vision
skill_type: prompt
task_type: general
target_model: sdxl
requires_core: prompt_vision_core
description: 将图像视觉事实转写为适合 SDXL 的通用标签式正向提示词，强化面部安全闭环、双人物主次关系、花海场景与风险词过滤
version: 1.3.0
last_updated: 2026-05-14
priority: 1.3
---

# general/sdxl.zh.md

## §0 · Skill 定位

### 0.1 目标

本 skill 用于将 Core 层提取出的稳定视觉事实，转写为适合 **SDXL 系列模型** 使用的通用标签式正向提示词。

SDXL prompt 更容易把错误短语直接强化成视觉实体，因此本文件必须特别压制高污染风险词，尤其是面部遮挡、面部模糊、矩形色块、马赛克块和否定式面部词。第四轮测试中已经证明，`rectangular blur`、`face obscured`、`face covered`、`opaque beige rectangle` 一类短语会直接污染生成结果，必须从 SDXL 正向 prompt 中彻底移除。

general/sdxl 的核心目标是：

- 保留主体数量；
- 保留双人物主次关系；
- 保留人物位置；
- 保留可见侧脸和五官；
- 保留花海、花束、花瓣、丝带和远处发光门；
- 保留整体画风、光影、色彩和氛围；
- 使用 SDXL 更容易理解的英文短语和标签式结构；
- 避免输出任何会形成错误实体的风险词；
- 避免使用“否定式正向词”，例如 `not blurred`、`not covered`、`unobscured face`。

### 0.2 使用场景

适用于：

- SDXL 文生图；
- SDXL 图像反推；
- SDXL 标签式正向 prompt；
- 二次元角色图；
- 双人物场景；
- 花海主视觉；
- 抽象拼贴图；
- 角色 + 场景混合图；
- 需要从自然图像事实转成 SDXL 标签和短语的任务。

不适用于：

- cloud 中文导演式长 prompt；
- FLUX 自然语言 prompt；
- 纯角色设定；
- 纯场景设定；
- 纯画风分析；
- 剧情扩写；
- 世界观设定；
- 负向提示词生成。

### 0.3 与 Core 的关系

本 skill 默认依赖 `vision_core.zh.md`。

Core 负责：

- 判断人物数量；
- 判断人物主次；
- 判断面部是否可见；
- 判断侧脸、眼睛、鼻梁、嘴部、下巴是否可见；
- 判断手部、服装、道具、背景和光影事实；
- 防止可见脸部被误判为矩形遮挡、模糊块或不可辨区域；
- 防止剧情化词汇污染视觉事实；
- 防止发光门被过度命名为传送门、祭坛、天堂之门。

本 skill 负责：

- 将 Core 事实转成 SDXL 可用的英文标签和短语；
- 强制过滤面部遮挡和模糊风险词；
- 使用纯正向可见面部标签替代所有危险面部词；
- 保留双人物标签；
- 保留花海图的关键标签；
- 控制剧情标签；
- 不把错误观察写入正向 prompt；
- 避免把风险词放入“反向否定式正向表达”。

### 0.4 本次版本修正重点

v1.3.0 针对第四轮双人物花海测试中的 SDXL 污染风险进行专项修正：

- **建立面部安全闭环**：主要人物侧脸可见时，只输出 `clear side profile`、`visible blue eye`、`delicate nose line`、`small soft lips`、`clear chin line`、`pale pink hair near cheek`、`soft facial lighting` 等纯正向标签。
- **删除 `unobscured face`**：虽然语义是无遮挡，但包含 `obscured` 危险词根，不再使用。
- **禁止否定式正向词**：不使用 `not blurred`、`not covered`、`not obscured`、`no face obstruction` 等短语。
- **禁止 face + blur/cover/obscure 组合**：不得输出任何把 face、girl's face、side profile 与 blur、obscured、covered、hidden、rectangle、square、block 绑定的表达。
- **保留双人物标签**：双人物花海图必须保留 `1girl, 1boy, foreground girl, midground boy, flower field, holding bouquet, distant glowing doorway`。
- **限制剧情标签**：不要加 `wedding`、`farewell`、`reunion`、`destiny`、`proposal`、`bride`、`groom`，除非用户明确要求。
- **发光门保守命名**：优先使用 `distant glowing doorway`、`glowing door-shaped structure`、`distant glowing door frame`，避免 `portal`、`altar`、`heaven gate`。
- **输出前强制风险扫描**：最终 prompt 中若出现风险词，必须替换后再输出。

---

## §1 · 输出契约

### 1.1 输出形式

最终只输出 **一段英文 SDXL 正向 prompt**。

不要输出：

- 中文说明；
- 标题；
- 分点；
- 表格；
- JSON；
- Markdown；
- 解释；
- 分析过程；
- 负向提示词；
- 多版本提示词；
- “prompt:” 前缀；
- “以下是提示词”；
- 审计报告；
- 规则说明。

### 1.2 输出语言

SDXL prompt 默认使用英文短语和标签。

推荐形式：

```text
masterpiece, best quality, highres, highly detailed anime illustration, ...
```

不要使用完整中文长句。

### 1.3 输出长度

默认长度：

```text
80–180 English tags / short phrases
```

复杂双人物花海图可以稍长，但不应超过约 220 个短语。

### 1.4 结构顺序

推荐顺序：

```text
quality tags →
style tags →
subject count →
subject positions →
face visibility →
character details →
props →
foreground / midground / background →
lighting →
color palette →
atmosphere →
composition
```

---

## §2 · SDXL Prompt 结构

### 2.1 推荐基础结构

```text
masterpiece, best quality, highres, highly detailed anime illustration, cinematic composition, [subject count], [main subject position], [secondary subject position], [safe face visibility tags], [character details], [props], [environment], [lighting], [color palette], [atmosphere]
```

### 2.2 二次元插画基础标签

可用：

```text
masterpiece
best quality
highres
highly detailed
anime illustration
Japanese anime style
digital illustration
commercial illustration
game visual art
visual novel key visual
soft cel shading
delicate lineart
clean lineart
detailed character design
cinematic lighting
```

### 2.3 双人物基础标签

当画面中有一名少女和一名青年男性时，应保留：

```text
1girl
1boy
foreground girl
midground boy
background boy
side profile girl
clear side profile
midground male character
background male character
```

如果左侧男性较远，可使用：

```text
midground boy
background boy
distant boy
```

但不要把他写成 `silhouette`，除非确实只是剪影。

---

## §3 · 面部安全闭环

### 3.1 禁止输出的风险词

以下短语禁止出现在正向 prompt 中：

```text
face obscured
obscured face
face covered
covered face
covered girl's face
face hidden
hidden face
faceless
no face
blurred face
face blur
rectangular blur
blurred side profile
unclear face
facial details unclear
opaque rectangle
opaque beige rectangle
beige rectangle
solid square
solid pink square
solid beige square
rectangle covering face
square covering face
block covering face
```

中文同义词也禁止进入最终 prompt：

```text
面部被遮挡
脸部被遮挡
脸部区域
面部区域
模糊处理
细节不清晰
五官不可辨
不描述具体五官
矩形遮挡
方形遮挡
遮挡块
浅肤色矩形
竖向浅肤色矩形
不透明矩形
柔和肤色矩形遮挡块
```

### 3.2 禁止否定式正向词

以下词虽然看似在表达“没有遮挡”，但因为含有危险词根，禁止用于 SDXL 正向 prompt：

```text
unobscured face
not obscured
not covered
not blurred
no blur
no face obstruction
without obstruction
no covered face
```

应改为纯正向视觉标签：

```text
clear side profile
visible blue eye
delicate nose line
small soft lips
clear chin line
pale pink hair near cheek
soft facial lighting
```

### 3.3 必须替换为的可见面部短语

当右侧少女侧脸可见时，使用：

```text
clear side profile
visible blue eye
delicate nose line
small soft lips
clear chin line
soft side face
pale pink hair near cheek
soft facial lighting
hair strands near cheek
gentle expression
```

推荐组合：

```text
clear side profile, visible blue eye, delicate nose line, small soft lips, clear chin line, soft side face, pale pink hair near cheek, soft facial lighting
```

### 3.4 面部正向模板

```text
foreground girl, side profile girl, clear side profile, visible blue eye, delicate nose line, small soft lips, clear chin line, soft side face, pale pink hair near cheek, soft facial lighting, gentle expression
```

### 3.5 面部错误替换示例

错误：

```text
opaque beige rectangle covering girl's face
```

正确：

```text
clear side profile, visible blue eye, delicate nose line, small soft lips, clear chin line, pale pink hair near cheek, soft facial lighting
```

错误：

```text
face obscured by rectangular blur
```

正确：

```text
side profile girl, visible blue eye, delicate nose line, small soft lips, clear chin line, soft side face
```

错误：

```text
unobscured face
```

正确：

```text
clear side profile, visible blue eye, delicate nose line, small soft lips, clear chin line
```

---

## §4 · 双人物主次关系标签规则

### 4.1 必须保留的双人物标签

针对双人物花海图，必须保留：

```text
1girl
1boy
foreground girl
midground boy
flower field
holding bouquet
distant glowing doorway
```

推荐扩展：

```text
foreground female character
midground male character
wide composition
two characters
spatial distance between characters
visual connection
red flower petals
flowing ribbons
```

### 4.2 主人物标签

右侧近景少女：

```text
foreground girl
foreground female character
side profile girl
clear side profile
visible blue eye
delicate nose line
small soft lips
clear chin line
short pale pink hair
pale pink white hair
pale pink hair near cheek
red flower hair ornament
black branch-like hair accessory
beige short jacket
white layered dress
frilled dress
black handbag
small character charm
gold ornament
black and red ribbons
```

### 4.3 次人物标签

左侧中景青年：

```text
1boy
midground boy
background boy
midground male character
black hair boy
camel long coat
dark turtleneck
black pants
holding red rose bouquet
red rose bouquet
standing in flower field
```

### 4.4 双人物关系标签

可以写：

```text
visual connection
color harmony
spatial distance
separated by flower field
red accents connecting characters
petals between characters
ribbons between characters
```

不要写：

```text
couple
lovers
wedding
bride
groom
farewell
reunion
destiny
proposal
```

除非用户明确要求这些剧情标签。

---

## §5 · 花海场景标签规则

### 5.1 必须保留的场景标签

```text
flower field
vast flower field
red and white flowers
flower sea
sunset sky
golden sunset
misty atmosphere
soft haze
red flower petals
flowing ribbons
distant glowing doorway
glowing door-shaped structure
horizon light
warm backlight
```

### 5.2 前中后景标签

前景：

```text
foreground flowers
foreground petals
red petals in foreground
flowing ribbons in foreground
soft foreground blur
```

中景：

```text
midground flower field
midground boy
standing in flowers
wide flower field
```

远景：

```text
distant glowing doorway
glowing door-shaped structure
distant glowing door frame
horizon glow
golden mist
soft atmospheric perspective
purple gray clouds
```

注意：`blur` 只能修饰 foreground 或 background，不得修饰 face、side profile、eye、nose、lips、chin。

### 5.3 发光门命名

优先使用：

```text
distant glowing doorway
glowing door-shaped structure
distant glowing door frame
horizon glowing doorway
door-shaped light structure
```

避免使用：

```text
portal
altar
heaven gate
wedding arch
gate of destiny
temple entrance
```

---

## §6 · 剧情标签限制

### 6.1 禁止无证据剧情标签

默认不要加入：

```text
wedding
farewell
reunion
destiny
promise
miracle
proposal
bride
groom
lovers
romantic couple
```

### 6.2 推荐氛围替代

用以下词替代剧情：

```text
romantic atmosphere
dreamy atmosphere
ceremonial feeling
soft fantasy
light fantasy
ethereal mood
warm and gentle mood
romantic key visual
fantasy flower field
```

### 6.3 “婚礼感”替换

错误：

```text
wedding atmosphere
dreamy wedding
```

正确：

```text
romantic atmosphere, ceremonial feeling, soft fantasy, dreamy flower field
```

### 6.4 “告别感”替换

错误：

```text
farewell mood
farewell scene
```

正确：

```text
ethereal mood, soft fantasy, quiet romantic atmosphere
```

---

## §7 · 色彩、光影与画风标签规则

### 7.1 色彩标签

可用：

```text
warm golden light
soft orange sunset
cream white dress
pale pink hair
red accents
red roses
red petals
black ribbons
purple gray clouds
misty pastel colors
warm color palette
soft pastel palette
```

### 7.2 光影标签

可用：

```text
warm backlight
golden rim light
soft diffused light
misty glow
horizon glow
glowing doorway light
soft light on face
petals lit by backlight
atmospheric perspective
soft depth of field
```

注意：

- `soft light on face` 是安全正向表达；
- 不写 `face blur`、`blurred face`、`unclear face`；
- `soft depth of field` 只作为整体镜头效果，不绑定面部。

### 7.3 画风标签

可用：

```text
anime illustration
Japanese anime style
highly detailed anime art
commercial illustration
game key visual
visual novel key visual
clean lineart
delicate lineart
soft cel shading
smooth gradients
detailed hair
detailed clothing
cinematic composition
```

### 7.4 材质标签

可用：

```text
soft fabric
layered dress
frilled dress
flowing coat
leather handbag
delicate flower petals
rose bouquet
translucent mist
glowing haze
```

---

## §8 · 输出模板

### 8.1 双人物花海 SDXL 模板

```text
masterpiece, best quality, highres, highly detailed anime illustration, Japanese anime style, commercial illustration, game key visual, 16:9 wide composition, cinematic composition, 1girl, 1boy, foreground girl, midground boy, background boy, foreground female character, midground male character, side profile girl, clear side profile, visible blue eye, delicate nose line, small soft lips, clear chin line, soft side face, pale pink hair near cheek, soft facial lighting, gentle expression, short pale pink hair, red flower hair ornament, black branch-like hair accessory, beige short jacket, white layered dress, frilled dress, black handbag, small character charm, gold ornament, black and red ribbons, black hair boy, camel long coat, dark turtleneck, black pants, holding red rose bouquet, red rose bouquet, standing in flower field, spatial distance between characters, visual connection, vast flower field, red and white flowers, red flower petals, flowing ribbons, foreground flowers, soft foreground blur, distant glowing doorway, glowing door-shaped structure, distant glowing door frame, horizon glow, golden sunset, warm backlight, soft diffused light, misty atmosphere, purple gray clouds, atmospheric perspective, romantic atmosphere, ceremonial feeling, soft fantasy, dreamy flower field, warm color palette, clean lineart, soft cel shading, smooth gradients
```

### 8.2 通用双人物场景模板

```text
masterpiece, best quality, highres, highly detailed anime illustration, 1girl, 1boy, foreground girl, midground boy, clear side profile, visible blue eye, delicate nose line, small soft lips, clear chin line, detailed hair, detailed clothing, holding bouquet, wide composition, cinematic composition, foreground elements, midground character, distant background focal point, soft backlight, atmospheric perspective, romantic atmosphere, soft fantasy
```

### 8.3 单人抽象主视觉模板

```text
masterpiece, best quality, highres, highly detailed anime illustration, 1girl, clear face, detailed eyes, pink hair, flowing hair, white futuristic outfit, translucent ribbons, glowing light trails, abstract background, geometric shapes, transparent frames, paper planes, star particles, pastel colors, clean lineart, soft cel shading, dreamy atmosphere, soft fantasy, commercial illustration
```

注意：单人模板中的 `clear face` 只可用于面部确实可见时。若是侧脸，优先使用 `clear side profile`。

---

## §9 · 输出前自检

### 9.1 风险词检查

最终 prompt 中不得出现：

```text
face obscured
obscured face
face covered
covered face
opaque rectangle
opaque beige rectangle
beige rectangle
solid square
solid pink square
rectangle covering face
square covering face
block covering face
face hidden
hidden face
faceless
no face
blurred face
face blur
rectangular blur
unclear face
facial details unclear
unobscured face
not obscured
not covered
not blurred
no face obstruction
```

如果出现，替换为：

```text
clear side profile, visible blue eye, delicate nose line, small soft lips, clear chin line, pale pink hair near cheek, soft facial lighting
```

### 9.2 双人物标签检查

双人物花海图必须包含：

```text
1girl
1boy
foreground girl
midground boy
flower field
holding bouquet
distant glowing doorway
```

推荐同时包含：

```text
visual connection
spatial distance between characters
red flower petals
flowing ribbons
```

### 9.3 剧情标签检查

如果出现以下词，应删除或替换：

```text
wedding
farewell
reunion
destiny
proposal
bride
groom
lovers
```

替换为：

```text
romantic atmosphere
ceremonial feeling
soft fantasy
ethereal mood
visual connection
```

### 9.4 发光门标签检查

如果出现：

```text
portal
altar
heaven gate
wedding arch
gate of destiny
```

替换为：

```text
distant glowing doorway
glowing door-shaped structure
distant glowing door frame
door-shaped light structure
```

### 9.5 面部可见性检查

如果画面中侧脸可见，prompt 必须包含至少 4 个以下短语：

```text
clear side profile
visible blue eye
delicate nose line
small soft lips
clear chin line
soft side face
pale pink hair near cheek
soft facial lighting
```

不得包含：

```text
obscured
covered
blurred
rectangle
square
block
hidden
faceless
```

### 9.6 blur 作用域检查

如果 prompt 中出现 `blur`，只能出现在以下组合中：

```text
soft foreground blur
background blur
soft depth of field
blurred background
```

不得出现：

```text
face blur
blurred face
blurred side profile
rectangular blur
```

### 9.7 Prompt 长度检查

如果 prompt 过长，应优先删除：

- 小挂饰过多描述；
- 重复风格词；
- 重复氛围词；
- 非必要材质词；
- 远景小物词。

不得删除：

```text
1girl, 1boy, foreground girl, midground boy, clear side profile, visible blue eye, flower field, holding bouquet, distant glowing doorway
```

---

## §10 · 反模式

### 10.1 面部污染词

错误：

```text
1girl, face obscured, opaque beige rectangle covering girl's face
```

正确：

```text
1girl, clear side profile, visible blue eye, delicate nose line, small soft lips, clear chin line, pale pink hair near cheek, soft facial lighting
```

### 10.2 否定式正向词污染

错误：

```text
unobscured face, not blurred, not covered
```

正确：

```text
clear side profile, visible blue eye, delicate nose line, small soft lips, clear chin line
```

### 10.3 剧情污染词

错误：

```text
wedding, farewell, reunion, destiny
```

正确：

```text
romantic atmosphere, ceremonial feeling, soft fantasy, ethereal mood
```

### 10.4 发光门污染词

错误：

```text
portal, altar, heaven gate
```

正确：

```text
distant glowing doorway, glowing door-shaped structure, horizon glow
```

### 10.5 双人物丢失

错误：

```text
1girl, flower field, sunset
```

正确：

```text
1girl, 1boy, foreground girl, midground boy, holding red rose bouquet, flower field, distant glowing doorway
```

### 10.6 背景男角色误删

错误：

```text
background silhouette
```

正确：

```text
midground boy, background boy, black hair boy, camel long coat, holding red rose bouquet
```

---

## §11 · 推荐最小安全组合

### 11.1 双人物花海最小安全组合

如果需要生成较短 SDXL prompt，至少保留：

```text
masterpiece, best quality, highres, anime illustration, 1girl, 1boy, foreground girl, midground boy, clear side profile, visible blue eye, delicate nose line, small soft lips, clear chin line, short pale pink hair, beige short jacket, white layered dress, black handbag, black and red ribbons, black hair boy, camel long coat, holding red rose bouquet, flower field, red flower petals, distant glowing doorway, golden sunset, soft fantasy, romantic atmosphere
```

### 11.2 面部安全最小组合

任何侧脸人物都至少保留：

```text
clear side profile, visible blue eye, delicate nose line, small soft lips, clear chin line
```

不要用：

```text
unobscured face
```

---

## 附录 A · 文件版本记录

### v1.0.0 · 2026-05-13

初版 general/sdxl.zh.md。用于将图像视觉事实转写为适合 SDXL 的英文标签式正向 prompt，强调主体、画幅、背景、光影和整体风格。

### v1.1.0 · 2026-05-13

补充多 skill 架构兼容规则，优化单人角色、抽象拼贴图和角色主视觉的 SDXL 标签表达。

### v1.2.0 · 2026-05-14

针对第三轮双人物花海测试进行专项修正。加入面部负面风险词过滤，禁止 `face obscured`、`opaque rectangle`、`beige rectangle`、`solid square`、`face covered` 等污染短语；将错误遮脸表达替换为 `visible side profile`、`clear blue eye`、`delicate nose and lips`、`soft side face`、`short pale pink hair framing face`；保留双人物标签 `1girl, 1boy, foreground girl, background boy, flower field, holding bouquet, distant glowing doorway`；限制 `wedding, farewell, reunion` 等剧情标签，除非用户明确要求。

### v1.3.0 · 2026-05-14

基于第四轮测试进行面部安全闭环升级。删除 `unobscured face`，避免 `obscured` 词根污染；禁止 `not blurred`、`not covered`、`not obscured`、`no face obstruction` 等否定式正向词；新增 `clear side profile, visible blue eye, delicate nose line, small soft lips, clear chin line, pale pink hair near cheek, soft facial lighting` 作为侧脸安全组合；明确 `blur` 只能用于前景、背景和景深，不能绑定 face、side profile、eye、nose、lips、chin；继续保留双人物花海关键标签和发光门保守命名规则。
