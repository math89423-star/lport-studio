---
skill_id: prompt_vision_style_reference_sdxl
language: zh
plugin_name: prompt_vision
skill_type: prompt
task_type: style_reference
target_model: sdxl
requires_core: prompt_vision_core
description: 将图像视觉事实转写为适合 SDXL 模型的画风、色彩、光影、材质与渲染参考型标签式正向提示词
version: 1.0.0
last_updated: 2026-05-13
priority: 1.0
---

# style_reference/sdxl.zh.md

## §0 · Skill 定位

### 0.1 目标

本 skill 用于将图像中的稳定视觉事实转写为适合 **SDXL 模型** 使用的画风参考型正向提示词。

它的核心目标不是完整复刻人物姿态、角色设定或场景环境，而是将参考图中的画风、线稿、上色、色彩、光影、材质、构成语言和商业插画质感压缩成 SDXL 更容易响应的标签式 prompt。

本 skill 重点强化：

- 图像媒介；
- 整体画风；
- 线稿风格；
- 上色方式；
- 阴影类型；
- 高光方式；
- 主色调；
- 冷暖关系；
- 明暗关系；
- 光影氛围；
- 材质表现；
- 半透明效果；
- 发光粒子；
- 抽象构成；
- 商业插画完成度；
- 游戏视觉美术感。

### 0.2 使用场景

适用于：

- SDXL 画风参考；
- 风格迁移式 prompt；
- 同风格再创作；
- 二次元商业插画风格提取；
- 游戏角色宣传图风格提取；
- 抽象拼贴角色图风格提取；
- 夜景插画风格提取；
- ComfyUI / WebUI / A1111 / Fooocus 等 SDXL 工作流；
- 将自然语言风格描述压缩为 SDXL 风格标签。

不适合作为：

- FLUX 自然语言风格 prompt；
- cloud 导演式风格 prompt；
- 精确姿态复刻 prompt；
- 完整角色设定 prompt；
- 完整场景环境 prompt；
- 图像审计报告；
- 艺术评论；
- 画师归因。

---

## §1 · 输入依赖

### 1.1 依赖 Core Skill

本 skill 默认已经加载或继承 `vision_core.zh.md` 的核心规则，包括：

- 图像媒介与视觉事实判断；
- 主体数量与主次关系判断；
- 服装归属规则；
- 道具归属规则；
- 线性元素归属规则；
- 抽象背景与真实空间判断；
- 小物体、文字和压缩图低置信度策略；
- 光影与材质基础识别；
- 视觉效果与制作流程区分；
- 去审计化原则。

本 skill 不重新进行完整视觉审计，只负责将稳定的风格事实压缩为 SDXL 可用的风格参考标签式 prompt。

### 1.2 输入可能来自两种形式

#### 形式一：直接图像输入

模型直接读取图像，并结合 `vision_core.zh.md` 与本 skill 生成最终 SDXL 风格参考 prompt。

#### 形式二：视觉事实中间稿

上游模型或 core skill 已经生成视觉事实，本 skill 将其改写为画风参考型 SDXL prompt。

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
- 艺术评论。

### 2.2 输出语言

最终 prompt 默认以 **英文标签和英文短语为主**，因为大多数 SDXL 模型、Checkpoint、LoRA 和风格相关语义更适配英文标签。

推荐形式：

```text
masterpiece, best quality, anime style, Japanese digital illustration, clean lineart, soft cel shading, soft gradient shading, pastel colors, glowing particles, translucent light effects, commercial illustration
```

不推荐形式：

```text
高精度日系二次元数字插画，整体采用商业插画风格，线稿清晰，上色柔和……
```

### 2.3 输出长度

默认长度：

```text
100–240 英文词或等量标签
```

复杂画风可扩展到 260–300 词，但不应堆叠无效风格词。

### 2.4 权重形式

允许对核心风格标签使用少量权重：

```text
(clean lineart:1.15), (soft cel shading:1.2), (pastel color palette:1.15), (glowing particles:1.1)
```

默认权重数量不超过 5 个。

禁止整段大量权重化。

---

## §3 · SDXL 风格参考提示词原则

### 3.1 风格标签必须前置

style_reference/sdxl 与 general/sdxl 的区别在于：  
风格、线稿、上色、色彩和光影必须比具体角色细节更靠前。

推荐顺序：

```text
quality tags →
medium / style tags →
lineart tags →
coloring / shading tags →
color palette tags →
lighting tags →
material / texture tags →
composition style tags →
brief subject carrier →
brief background carrier →
rendering finish tags
```

### 3.2 主体只作为风格承载

本 skill 中，主体不是展开重点。主体只用于说明风格作用对象。

例如：

```text
1girl, character focus, pink hair, fantasy outfit
```

即可，不需要完整描述每个手部、腿部、服装结构。

### 3.3 避免内容复述压过风格

错误倾向：

```text
1girl, pink hair, amber eyes, white dress, black cat, floating frames, ribbons, small bird, paper fragments
```

问题：像内容清单，不像风格参考。

更适合本 skill：

```text
anime style, commercial illustration, clean lineart, soft cel shading, pastel color palette, translucent light effects, abstract geometric composition, glowing particles, polished character art
```

### 3.4 每个风格词都要有视觉落点

避免空泛标签：

```text
beautiful, stunning, amazing, gorgeous, aesthetic
```

推荐可生成标签：

```text
clean lineart, detailed hair, soft cel shading, soft gradient shading, rim light, glowing particles, translucent fabric, polished illustration
```

---

## §4 · 信息优先级

### 4.1 必须优先保留

1. 图像媒介；
2. 画风类型；
3. 线稿；
4. 上色方式；
5. 阴影方式；
6. 高光方式；
7. 主色调；
8. 冷暖关系；
9. 光影类型；
10. 材质落点；
11. 背景构成语言；
12. 商业插画完成度；
13. 渲染质感。

### 4.2 应简要保留

- 主体类型；
- 主体数量；
- 角色或场景作为风格承载；
- 大致背景类型；
- 主要视觉元素；
- 主道具或光效元素；
- 主要色彩对象。

### 4.3 可压缩或省略

- 精确左右手；
- 精确左右腿；
- 复杂支撑点；
- 具体手指；
- 不清楚脚部；
- 小饰品；
- 远景模糊物；
- 小型文字；
- 缩略图内容；
- 复杂剧情或身份设定。

---

## §5 · 推荐标签顺序

### 5.1 标准顺序

```text
masterpiece, best quality,
anime style / digital illustration / commercial illustration,
clean lineart,
cel shading / soft cel shading / soft gradient shading,
color palette tags,
lighting tags,
material and effect tags,
composition style tags,
brief subject carrier,
brief background carrier,
rendering finish tags
```

### 5.2 推荐完整结构

```text
masterpiece, best quality, high quality,
[medium and style tags],
[lineart tags],
[coloring and shading tags],
[color palette tags],
[lighting and glow tags],
[material and texture tags],
[composition and background style tags],
[brief subject tags],
[brief background tags],
[finish and rendering tags]
```

### 5.3 风格前置示例

```text
masterpiece, best quality, anime style, Japanese digital illustration, commercial illustration, clean lineart, soft cel shading, soft gradient shading, pastel color palette, high-key lighting, translucent light effects, glowing particles, 1girl, character focus, abstract geometric background
```

---

## §6 · 媒介与画风标签规则

### 6.1 可使用的媒介标签

可写：

```text
digital illustration, anime style, Japanese anime illustration, commercial illustration, game character art, character illustration, visual novel style, card illustration, polished illustration, high quality illustration
```

### 6.2 二次元商业插画标签

可写：

```text
anime style, Japanese anime illustration, commercial illustration, game character art, polished character art, detailed character illustration, clean lineart, soft cel shading
```

### 6.3 抽象主视觉标签

可写：

```text
abstract composition, abstract geometric background, geometric design, graphic design elements, transparent frames, floating panels, interface lines, layered composition, poster composition
```

### 6.4 夜景商业插画标签

可写：

```text
night scene, warm lantern light, deep blue background, orange highlights, cool and warm contrast, reflective water, atmospheric lighting, depth of field
```

### 6.5 不要无证据使用的标签

不要无证据写：

```text
3d render, photorealistic, realistic photography, blender, c4d, octane render, oil painting, watercolor, official art, artist name
```

如果只是有立体感，可写：

```text
digital rendering, polished illustration, volumetric feeling, detailed lighting
```

---

## §7 · 线稿与边缘处理标签规则

### 7.1 线稿标签

可使用：

```text
clean lineart, fine lineart, delicate lineart, crisp outlines, sharp outlines, detailed linework, thin outlines, refined lineart
```

### 7.2 主体与背景线稿区分

可写：

```text
clean character outline, detailed hair linework, soft background lines, faint geometric lines
```

### 7.3 不要只写 detailed

错误：

```text
detailed
```

更好：

```text
detailed hair linework, clean clothing edges, refined character outline
```

### 7.4 推荐组合

```text
clean lineart, fine lineart, detailed hair linework, crisp character outline
```

或：

```text
clean lineart, soft background lines, transparent geometric lines
```

---

## §8 · 上色、阴影与高光标签规则

### 8.1 上色标签

可使用：

```text
cel shading, soft cel shading, soft gradient shading, smooth shading, flat colors, delicate shading, polished coloring, vibrant coloring, translucent coloring
```

### 8.2 阴影标签

可使用：

```text
soft shadows, smooth shadows, gradient shadows, cool shadows, warm reflected light, gentle shadow, layered shadows
```

### 8.3 高光标签

可使用：

```text
bright highlights, rim light, edge highlights, hair highlights, eye highlights, glowing highlights, specular highlights, soft glow, luminous accents
```

### 8.4 眼睛、发丝和服装高光

可写：

```text
glossy eyes, sparkling eyes, detailed eyes, hair highlights, rim-lit hair, glowing clothing edges
```

### 8.5 推荐组合

```text
soft cel shading, soft gradient shading, clean lineart, hair highlights, glossy eyes, rim light
```

---

## §9 · 色彩方案标签规则

### 9.1 色彩结构标签

可使用：

```text
pastel color palette, vivid colors, high saturation, low saturation background, bright color palette, soft colors, warm colors, cool colors, cool and warm contrast, harmonious colors
```

### 9.2 常见色彩组合

梦幻科幻：

```text
pink and cyan palette, pastel pink, cyan accents, lavender tones, white highlights, blue gray background
```

东方夜景：

```text
deep blue background, warm orange light, golden highlights, black and red accents, cool and warm contrast
```

清透高键：

```text
high-key colors, bright white background, soft pastel colors, translucent colors, airy color palette
```

游戏主视觉：

```text
vivid colors, high saturation, polished colors, rich color contrast, glowing accents
```

### 9.3 色彩分布标签

可写：

```text
pink hair, cyan light effects, golden accents, orange highlights, deep blue background, white clothing, lavender shadows
```

### 9.4 避免空泛色彩词

不要只写：

```text
beautiful colors, nice colors
```

应写：

```text
pastel pink, cyan accents, lavender tones, golden highlights, deep blue background
```

---

## §10 · 光影与氛围标签规则

### 10.1 光影标签

可使用：

```text
soft lighting, high-key lighting, warm lighting, cool lighting, rim lighting, backlight, diffused light, glowing light, ambient light, atmospheric lighting, cinematic lighting
```

### 10.2 高键梦幻光影

可写：

```text
high-key lighting, diffused light, white glow, soft glow, glowing particles, translucent light effects, airy atmosphere
```

### 10.3 夜景暖光

可写：

```text
warm lantern light, golden light, orange highlights, deep blue shadows, reflective light, glowing lanterns, atmospheric night lighting
```

### 10.4 科幻光效

可写：

```text
cyan glow, pink glow, glowing light trails, energy ribbons, translucent light ribbons, star particles, lens flare, luminous effects
```

### 10.5 不要只写 lighting

错误：

```text
good lighting
```

正确：

```text
soft lighting, rim light, glowing particles, translucent light effects
```

---

## §11 · 材质与视觉效果标签规则

### 11.1 材质标签必须绑定对象

可写：

```text
translucent fabric, flowing fabric, metallic ornaments, glossy eyes, soft skin shading, detailed hair, paper lantern glow, reflective water, wooden texture, plush texture, glass-like transparent panels
```

### 11.2 半透明材质

可使用：

```text
translucent fabric, sheer fabric, transparent layers, translucent light ribbons, glass-like panels, transparent frames
```

### 11.3 发光与粒子

可使用：

```text
glowing particles, star particles, light particles, luminous accents, light trails, glowing ribbons, sparkling effects
```

### 11.4 水面和夜景材质

可使用：

```text
reflective water, water reflections, golden reflections, glowing lanterns, paper lantern glow, wooden platform, atmospheric haze
```

### 11.5 玩偶和布料材质

可使用：

```text
plush texture, fabric texture, stitched details, button eyes
```

只有图中明确存在玩偶时使用。

### 11.6 不要过度猜材质

如果只是发光线条，不要写 sword、metal blade。  
如果只是透明图层，不要强写 glass wall。

稳健写法：

```text
transparent layers, translucent panels, glowing lines
```

---

## §12 · 构成语言标签规则

### 12.1 构成标签

可使用：

```text
layered composition, dynamic composition, diagonal composition, radial composition, circular composition, poster composition, graphic composition, abstract composition, foreground framing, depth of field
```

### 12.2 抽象拼贴构成

可使用：

```text
abstract geometric background, geometric shapes, transparent frames, floating panels, interface lines, colorful fragments, paper fragments, star particles, layered background
```

### 12.3 视觉引导元素

可使用：

```text
leading lines, flowing ribbons, light trails, motion lines, radiating lines, floating elements, dynamic flow
```

### 12.4 构成不要抢画风重点

style_reference/sdxl 中构成服务于风格。  
不要堆过多构图姿态标签，否则会变成 composition_pose。

推荐适度：

```text
layered composition, abstract geometric background, floating panels
```

而不是：

```text
dynamic diagonal composition, foreground perspective, tilted body, legs extended, hand near light trail
```

---

## §13 · 主体和背景压缩规则

### 13.1 主体作为风格承载

可写：

```text
1girl, solo, character focus, anime girl, pink long hair, fantasy outfit
```

不需要完整展开服装结构。

### 13.2 角色信息压缩

保留：

```text
pink long hair, amber eyes, fantasy outfit, futuristic outfit, flowing ribbons, glowing accessories
```

压缩：

- 手部动作；
- 腿部细节；
- 小饰品；
- 脚部；
- 不确定道具功能。

### 13.3 背景作为风格承载

抽象背景：

```text
abstract geometric background, transparent frames, floating panels, star particles
```

夜景背景：

```text
night scene, warm lantern light, reflective water, traditional buildings
```

高键背景：

```text
white background, high-key lighting, pastel background, soft glow
```

### 13.4 小元素压缩

小物体、缩略图、小文字、远景细节可写：

```text
small decorative elements, background fragments, faint thumbnails, tiny icons
```

不要过度命名。

---

## §14 · 权重使用规则

### 14.1 推荐加权对象

适合加权：

```text
(clean lineart:1.15)
(soft cel shading:1.2)
(soft gradient shading:1.15)
(pastel color palette:1.15)
(glowing particles:1.1)
(translucent light effects:1.1)
(commercial illustration:1.15)
```

### 14.2 不建议加权对象

不建议给小细节加权：

```text
(small accessories:1.3), (tiny icons:1.3), (background fragments:1.3)
```

### 14.3 权重数量

默认 3–5 个，最多不超过 8 个。

### 14.4 权重值

推荐范围：

```text
1.05–1.25
```

谨慎使用：

```text
1.3+
```

---

## §15 · 常见风格类型处理

### 15.1 日系二次元商业插画

推荐标签：

```text
anime style, Japanese anime illustration, commercial illustration, clean lineart, soft cel shading, soft gradient shading, detailed hair, glossy eyes, polished illustration
```

### 15.2 游戏角色宣传图

推荐标签：

```text
game character art, polished character art, commercial illustration, vivid colors, glowing accents, detailed outfit, clean lineart, dramatic lighting, high quality illustration
```

### 15.3 梦幻科幻角色主视觉

推荐标签：

```text
dreamy futuristic atmosphere, pastel pink and cyan palette, translucent light ribbons, glowing particles, abstract geometric background, high-key lighting, transparent frames, soft glow
```

### 15.4 东方幻想夜景插画

推荐标签：

```text
oriental fantasy, night scene, warm lantern light, deep blue background, golden highlights, reflective water, traditional buildings, romantic atmosphere, cool and warm contrast
```

### 15.5 抽象拼贴角色图

推荐标签：

```text
abstract composition, geometric background, transparent frames, floating panels, interface lines, colorful fragments, star particles, layered composition, graphic design elements
```

### 15.6 高键清透风格

推荐标签：

```text
high-key lighting, white glow, soft pastel colors, airy atmosphere, translucent layers, soft glow, diffused light
```

---

## §16 · 反模式

### 16.1 写成角色设定

错误：

```text
1girl, pink hair, amber eyes, white dress, black cat plush, cyan hair ribbon, metal ornaments, detailed costume
```

正确：

```text
anime style, commercial illustration, clean lineart, soft cel shading, pastel pink and cyan palette, translucent light effects, glowing particles, polished character art
```

### 16.2 写成构图姿态 prompt

错误：

```text
dynamic diagonal composition, tilted body, legs extended, foreground perspective, one hand near body
```

如果任务是风格参考，应压缩为：

```text
dynamic composition, flowing motion, layered composition
```

### 16.3 空泛风格词

错误：

```text
beautiful, gorgeous, amazing, stunning, nice colors
```

正确：

```text
clean lineart, soft cel shading, glowing particles, pastel color palette, soft gradient shading
```

### 16.4 制作流程臆断

错误：

```text
3d render, blender, c4d, photorealistic render
```

除非证据明确，应写：

```text
digital illustration, polished illustration, volumetric lighting feeling, detailed lighting
```

### 16.5 抽象背景实体化

错误：

```text
indoor room, wall, floor, framed photos
```

正确：

```text
abstract geometric background, transparent frames, floating panels, interface lines
```

### 16.6 光带误判武器

错误：

```text
sword, weapon, blade, holding weapon
```

style_reference 中更稳：

```text
glowing light trails, translucent ribbons, energy ribbons, luminous lines
```

---

## §17 · 输出模板

### 17.1 通用风格参考 SDXL 模板

```text
masterpiece, best quality, high quality, [medium tags], [style tags], [lineart tags], [coloring and shading tags], [color palette tags], [lighting tags], [material and effect tags], [composition style tags], [brief subject carrier], [brief background carrier], [rendering finish tags]
```

### 17.2 二次元商业插画模板

```text
masterpiece, best quality, anime style, Japanese anime illustration, commercial illustration, clean lineart, fine lineart, soft cel shading, soft gradient shading, detailed hair, glossy eyes, soft lighting, polished illustration, high quality illustration
```

### 17.3 梦幻科幻主视觉模板

```text
masterpiece, best quality, anime style, game character art, clean lineart, soft cel shading, soft gradient shading, pastel pink and cyan palette, high-key lighting, translucent light ribbons, glowing particles, transparent frames, abstract geometric background, dreamy futuristic atmosphere, polished character art
```

### 17.4 东方幻想夜景模板

```text
masterpiece, best quality, anime style, commercial illustration, clean lineart, soft cel shading, warm lantern light, deep blue background, golden highlights, cool and warm contrast, reflective water, glowing lanterns, atmospheric night lighting, oriental fantasy, romantic atmosphere, polished illustration
```

### 17.5 抽象拼贴风格模板

```text
masterpiece, best quality, anime style, digital illustration, clean lineart, soft cel shading, pastel color palette, abstract composition, abstract geometric background, transparent frames, floating panels, interface lines, colorful fragments, star particles, layered composition, soft glow, polished illustration
```

### 17.6 高键清透风格模板

```text
masterpiece, best quality, anime style, clean lineart, soft cel shading, soft gradient shading, high-key lighting, diffused light, white glow, pastel colors, translucent layers, glowing particles, airy atmosphere, delicate shading, polished illustration
```

### 17.7 低置信度保守风格模板

```text
masterpiece, best quality, anime style, digital illustration, clean lineart, soft cel shading, soft gradient shading, pastel color palette, soft lighting, glowing particles, translucent effects, layered composition, abstract background, small decorative elements, polished illustration
```

---

## §18 · 最终自检清单

输出前默默检查：

### 18.1 SDXL 格式

- [ ] 是否为逗号分隔标签式 prompt？
- [ ] 是否没有写成长段自然语言？
- [ ] 是否没有标题、解释、列表或 JSON？
- [ ] 是否只输出正向提示词？
- [ ] 是否主要使用英文标签？

### 18.2 风格前置

- [ ] 画风词是否靠前？
- [ ] 线稿词是否靠前？
- [ ] 上色和阴影词是否靠前？
- [ ] 色彩方案是否明确？
- [ ] 光影和材质是否没有被角色细节挤掉？

### 18.3 标签质量

- [ ] 是否都是可生成标签或短语？
- [ ] 是否避免 beautiful / stunning 等空泛词？
- [ ] 是否避免过长句？
- [ ] 是否避免重复同义标签？
- [ ] 是否控制在合适长度？

### 18.4 内容压缩

- [ ] 是否没有过度描述姿态？
- [ ] 是否没有强行写左右手和左右腿？
- [ ] 是否没有让小饰品、小图案挤占风格标签？
- [ ] 是否只保留主体作为风格承载？
- [ ] 是否没有写成 character_design 或 composition_pose prompt？

### 18.5 稳健性

- [ ] 是否没有把视觉效果写成不可确认制作流程？
- [ ] 是否没有把光带写成武器？
- [ ] 是否没有把衣摆写成袜子？
- [ ] 是否没有把抽象背景写成真实室内？
- [ ] 是否没有过度命名小型模糊物？
- [ ] 是否没有使用具体画师、品牌或软件名称？

### 18.6 权重控制

- [ ] 权重是否少而精？
- [ ] 是否只给核心画风、线稿、上色、色彩或光效加权？
- [ ] 权重值是否不过高？
- [ ] 是否没有整段权重化？

---

## 附录 A · 与 vision_core.zh.md 的关系

`vision_core.zh.md` 负责：

- 判断图像中哪些元素真实可见；
- 防止姿态、服装、道具、线性元素和背景误判；
- 防止视觉效果被写成不可确认制作流程；
- 控制小物体和压缩图细节的不确定性；
- 提供稳定视觉事实边界。

`style_reference/sdxl.zh.md` 负责：

- 将风格事实压缩为 SDXL 标签；
- 将画风、线稿、上色、色彩、光影、材质和构成语言前置；
- 控制标签密度；
- 控制权重使用；
- 避免自然语言长段落；
- 保持风格参考任务的聚焦。

二者关系：

```text
vision_core.zh.md = 看准与防错
style_reference/sdxl.zh.md = 压缩成 SDXL 风格参考标签
```

---

## 附录 B · 版本记录

### v1.0.0 · 2026-05-13

初版 style_reference/sdxl.zh.md。  
作为多 skill 架构中的 SDXL 画风参考输出层，依赖 `vision_core.zh.md` 的视觉事实抽取与误判防护规则，专注将图像中的画风、线稿、上色、阴影、高光、色彩、光影、材质、透明效果、发光粒子、背景构成和商业插画完成度转写为重点前置、英文标签为主、逗号分隔的 SDXL 正向提示词。该版本强调风格提炼、短语压缩、权重克制和误判防护，避免输出退化为自然语言长描述、角色设定、构图姿态 prompt、艺术评论或制作流程臆断。

