---
skill_id: prompt_vision_scene_environment_sdxl
language: zh
plugin_name: prompt_vision
skill_type: prompt
task_type: scene_environment
target_model: sdxl
requires_core: prompt_vision_core
description: 将图像视觉事实转写为适合 SDXL 模型的场景环境、空间层次、光影路径与氛围强化型标签式正向提示词
version: 1.0.0
last_updated: 2026-05-13
priority: 1.0
---

# scene_environment/sdxl.zh.md

## §0 · Skill 定位

### 0.1 目标

本 skill 用于将图像中的稳定视觉事实转写为适合 **SDXL 模型** 使用的场景环境强化型正向提示词。

它的核心目标不是完整复刻角色服装、人物姿态或画风系统，而是将参考图中的场景类型、前景、中景、背景、远景、天空、光源路径、倒影、反光、环境材质、空间纵深和氛围感压缩成 SDXL 更容易响应的标签式 prompt。

本 skill 重点强化：

- 场景类型；
- 画幅与场景构图；
- 前景元素；
- 中景承接结构；
- 背景与远景；
- 天空或上方空间；
- 建筑、自然物、水面、道路、室内结构或抽象空间；
- 透视与景深；
- 光源路径；
- 受光区域；
- 反光、倒影、雾化、空气感；
- 环境材质；
- 主色调与冷暖关系；
- 场景氛围；
- 主体与环境关系。

### 0.2 使用场景

适用于：

- SDXL 场景背景 prompt；
- 背景图反推；
- 环境氛围图反推；
- 角色场景融合图中的环境提取；
- 夜景、水乡、城市、森林、室内、科幻空间、抽象背景反推；
- ComfyUI / WebUI / A1111 / Fooocus 等 SDXL 工作流；
- 将自然语言场景描述压缩为 SDXL 标签式 prompt。

不适合作为：

- FLUX 自然语言场景 prompt；
- cloud 导演式场景 prompt；
- 精确角色设定 prompt；
- 精确人体姿态复刻 prompt；
- 纯画风参考 prompt；
- 场景小说设定；
- 剧情扩写；
- 图像审计报告。

---

## §1 · 输入依赖

### 1.1 依赖 Core Skill

本 skill 默认已经加载或继承 `vision_core.zh.md` 的核心规则，包括：

- 背景是现实场景还是抽象构成的判断；
- 主体、倒影、剪影、缩略图和装饰图案的区分；
- 抽象线条、透明画框、几何图层和真实空间结构的区分；
- 小物体、文字和压缩图低置信度策略；
- 光影与材质基础识别；
- 道具、线性元素和场景元素的归属规则；
- 去审计化原则。

本 skill 不重新进行完整视觉审计，只负责将稳定的场景环境事实压缩为 SDXL 可用的场景标签式 prompt。

### 1.2 输入可能来自两种形式

#### 形式一：直接图像输入

模型直接读取图像，并结合 `vision_core.zh.md` 与本 skill 生成最终 SDXL 场景环境 prompt。

#### 形式二：视觉事实中间稿

上游模型或 core skill 已经生成视觉事实，本 skill 将其改写为场景环境强化型 SDXL prompt。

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
- 场景剧情设定。

### 2.2 输出语言

最终 prompt 默认以 **英文标签和英文短语为主**，因为大多数 SDXL 模型、Checkpoint、LoRA 和场景相关语义更适配英文标签。

推荐形式：

```text
masterpiece, best quality, anime style, wide composition, night town, waterside scene, wooden platform, paper lanterns, reflective water, traditional buildings, deep blue night sky, warm lantern light, depth of field
```

不推荐形式：

```text
高精度日系二次元插画，画面表现夜晚的东方水乡灯会，前景有灯笼……
```

### 2.3 输出长度

默认长度：

```text
120–260 英文词或等量标签
```

复杂场景可扩展到 280–320 词，但不应堆叠无效细节。

### 2.4 权重形式

允许对场景核心信息使用少量权重：

```text
(waterside night scene:1.2), (warm lantern light:1.15), (reflective water:1.15), (depth of field:1.1)
```

默认权重数量不超过 5 个。

禁止整段大量权重化。

---

## §3 · SDXL 场景环境提示词原则

### 3.1 场景类型必须前置

scene_environment/sdxl 的重点是环境，因此场景类型、空间层次、光源和氛围必须靠前。

推荐顺序：

```text
quality tags →
style tags →
scene type →
composition / shot →
foreground →
midground →
background →
sky / distant space →
lighting →
reflection / atmosphere →
environment material →
brief subject relation →
rendering tags
```

### 3.2 人物只作为环境参照

本 skill 中，人物不是展开重点。人物只用于说明场景比例和视觉中心。

可写：

```text
small figure, character in midground, 1girl in scene, character as focal point
```

不要写大量角色服装细节。

### 3.3 不要把场景写成物体清单

错误倾向：

```text
lanterns, water, buildings, sky, flowers, bridge, boat
```

更适合本 skill：

```text
waterside night scene, wooden platform, foreground paper lanterns, reflective water, traditional buildings, bridge in background, floating lanterns, deep blue night sky
```

### 3.4 光影必须有场景落点

不要只写：

```text
good lighting, beautiful light
```

应写：

```text
warm lantern light, golden reflections, reflective water, glowing windows, atmospheric night lighting
```

---

## §4 · 信息优先级

### 4.1 必须优先保留

1. 场景类型；
2. 画幅与构图；
3. 前景；
4. 中景；
5. 背景；
6. 远景；
7. 天空或上方空间；
8. 光源类型；
9. 受光区域；
10. 倒影、反光或叠光；
11. 雾化、虚化或空气透视；
12. 环境材质；
13. 主色调；
14. 冷暖关系；
15. 主体与环境关系；
16. 渲染风格。

### 4.2 应简要保留

- 人物数量；
- 人物大致位置；
- 人物是否为视觉中心；
- 主道具是否影响环境；
- 场景中的大型动态元素；
- 背景是否真实或抽象；
- 景深和空间纵深。

### 4.3 可压缩或省略

- 角色服装小细节；
- 头饰；
- 精确左右手；
- 腿部服饰；
- 手指细节；
- 不影响环境的小饰品；
- 小型文字；
- 远景不可辨认图案；
- 背景缩略图具体内容；
- 剧情设定。

---

## §5 · 推荐标签顺序

### 5.1 标准顺序

```text
masterpiece, best quality,
anime style / digital illustration,
scene type,
wide composition / vertical composition,
foreground elements,
midground structure,
background elements,
sky / distant elements,
lighting tags,
reflection and atmosphere tags,
environment material tags,
brief subject tags,
rendering tags
```

### 5.2 推荐完整结构

```text
masterpiece, best quality, anime style, digital illustration,
[scene type],
[composition and shot],
[foreground],
[midground],
[background],
[sky or far distance],
[lighting],
[reflection / atmosphere],
[materials],
[brief subject relation],
[rendering style]
```

### 5.3 场景前置示例

```text
masterpiece, best quality, anime style, wide composition, waterside night scene, wooden platform, foreground paper lanterns, reflective water, floating lanterns, traditional buildings, deep blue night sky, warm lantern light, golden reflections, depth of field, soft cel shading
```

---

## §6 · 场景类型标签规则

### 6.1 现实户外场景标签

可使用：

```text
landscape, cityscape, street scene, night street, forest, beach, seaside, garden, mountain landscape, snow scene, ruins, village, townscape, old town, waterside town
```

### 6.2 东方水乡与古镇标签

可使用：

```text
waterside scene, waterside town, oriental town, traditional town, old town, wooden platform, water surface, floating lanterns, paper lanterns, traditional buildings, bridge, distant architecture
```

### 6.3 城市夜景标签

可使用：

```text
cityscape, urban night scene, neon lights, wet street, reflective street, skyscrapers, glowing windows, street lights, traffic lights, deep night sky, cinematic city lighting
```

### 6.4 自然环境标签

可使用：

```text
forest background, dense forest, grass field, flowers, tree branches, river, stream, mountain background, cloudy sky, moonlight, sunlight through trees, atmospheric haze
```

### 6.5 室内场景标签

只有明确室内证据时使用：

```text
interior, indoor scene, room, wooden floor, wall, window, furniture, table, chair, ceiling light, indoor lighting
```

不要把抽象几何线条误写成 indoor floor。

### 6.6 抽象背景标签

可使用：

```text
abstract background, abstract space, geometric background, abstract geometric background, transparent frames, floating panels, interface lines, colorful fragments, star particles, dreamy space, poster background
```

不要写成：

```text
room, floor, wall
```

除非真实室内证据明确。

### 6.7 科幻空间标签

可使用：

```text
sci-fi space, futuristic background, holographic panels, glowing interface, transparent screens, neon lines, blue glow, cyan glow, virtual space, digital space
```

---

## §7 · 画幅、构图与景深标签

### 7.1 画幅与构图

可使用：

```text
wide composition, horizontal composition, vertical composition, panoramic composition, centered composition, layered composition, depth composition, foreground framing, poster composition
```

如果画面是横向场景，优先写：

```text
wide composition, horizontal composition
```

### 7.2 景别和镜头

可使用：

```text
wide shot, medium shot, long shot, establishing shot, scenic shot, background focus, character in scene, foreground perspective
```

场景图推荐：

```text
wide shot, establishing shot, depth composition
```

### 7.3 景深与虚化

可使用：

```text
depth of field, background blur, foreground blur, soft focus, bokeh, atmospheric perspective, deep background, layered depth
```

夜景常用：

```text
soft bokeh, glowing bokeh, depth of field, distant lights
```

### 7.4 透视

可使用：

```text
linear perspective, perspective depth, foreground perspective, receding lines, deep perspective, environmental depth
```

抽象背景可写：

```text
layered depth, floating layers, transparent layers
```

---

## §8 · 前景标签规则

### 8.1 常见前景元素

可使用：

```text
foreground lanterns, foreground flowers, foreground leaves, foreground grass, foreground branches, foreground railing, foreground ribbons, foreground light trails, foreground objects, foreground blur
```

### 8.2 前景作用标签

可使用：

```text
foreground framing, foreground perspective, partial obstruction, layered foreground, close foreground, blurred foreground, glowing foreground
```

### 8.3 夜景水乡前景

可写：

```text
foreground paper lanterns, glowing lanterns, wooden lanterns, flower petals, wooden platform, warm foreground light
```

### 8.4 抽象前景

可写：

```text
foreground light trails, foreground geometric fragments, floating fragments, translucent shapes, glowing particles
```

### 8.5 前景不要过度具体

小物体不清时写：

```text
foreground details, small decorative elements, blurred foreground elements
```

不要硬命名。

---

## §9 · 中景标签规则

### 9.1 中景承接结构

可使用：

```text
wooden platform, stone path, bridge, water edge, street, stage, room interior, table, pathway, central space, midground structure
```

### 9.2 人物与中景关系

可使用：

```text
character in midground, 1girl in scene, small figure in scene, character as focal point, seated on platform, standing on path, figure near water
```

如果本 skill 用于纯场景，可省略人物。

### 9.3 中景空间连接

可使用：

```text
receding platform, path leading into background, bridge leading to background, water leading lines, midground depth
```

### 9.4 抽象中景

可使用：

```text
floating panels, transparent layers, central abstract space, layered geometric shapes
```

---

## §10 · 背景、远景与天空标签规则

### 10.1 背景结构

可使用：

```text
traditional buildings, distant architecture, wooden buildings, bridge in background, distant bridge, mountain background, forest background, city skyline, glowing windows
```

### 10.2 远景退后

可使用：

```text
distant background, blurred background, atmospheric perspective, hazy background, soft distant lights, faraway lights, receding background
```

### 10.3 天空

可使用：

```text
night sky, deep blue sky, starry sky, cloudy sky, sunset sky, bright sky, moonlit sky, sky lanterns, floating lanterns, glowing sky
```

### 10.4 东方夜景天空

可写：

```text
deep blue night sky, sky lanterns, floating lanterns, warm glowing lights, distant lanterns
```

### 10.5 抽象远景

可写：

```text
transparent frames, floating panels, faint thumbnails, abstract layers, geometric background, star particles, floating icons
```

不要把 faint thumbnails 当作真实人物主体。

---

## §11 · 光源路径与反射标签规则

### 11.1 光源标签

可使用：

```text
warm lantern light, golden light, glowing windows, soft light, diffused light, high-key lighting, neon lighting, moonlight, sunlight, backlight, rim light
```

### 11.2 夜景灯光

可使用：

```text
warm lantern light, paper lantern glow, glowing lanterns, orange highlights, golden highlights, deep blue shadows, atmospheric night lighting
```

### 11.3 水面反射

可使用：

```text
reflective water, water reflections, golden reflections, rippling reflections, glowing reflections, light reflected on water
```

### 11.4 地面反光

可使用：

```text
wet ground reflections, reflective street, glossy floor, neon reflections, puddle reflections
```

### 11.5 透明叠光

抽象背景可写：

```text
translucent light effects, transparent layers, glowing light trails, layered glow, soft glow, luminous particles
```

### 11.6 光源不要只列 light

错误：

```text
light, good lighting
```

正确：

```text
warm lantern light, golden reflections, soft bokeh, atmospheric night lighting
```

---

## §12 · 环境材质标签规则

### 12.1 材质必须落到环境对象

可使用：

```text
wooden texture, wooden platform, stone path, reflective water, paper lantern glow, glass reflections, metal railing, wet street, grass texture, tree branches, fog, mist, transparent panels
```

### 12.2 水乡材质

可写：

```text
wooden platform, reflective water, paper lanterns, floating lanterns, flower petals, wooden buildings, rippling water
```

### 12.3 城市材质

可写：

```text
wet asphalt, neon signs, glass buildings, metal railing, glowing windows, rain reflections
```

### 12.4 自然材质

可写：

```text
grass, flowers, leaves, tree bark, river water, rocks, mist, sunlight through leaves
```

### 12.5 抽象材质

可写：

```text
transparent panels, translucent shapes, glowing lines, geometric fragments, holographic panels, floating layers
```

### 12.6 不要孤立写质感

错误：

```text
rich materials, high quality texture
```

正确：

```text
wooden platform texture, reflective water, paper lantern glow
```

---

## §13 · 色彩与氛围标签规则

### 13.1 色彩标签

可使用：

```text
deep blue background, warm orange light, golden highlights, cool and warm contrast, pastel colors, vivid colors, blue and orange palette, pink and cyan palette, soft colors, high-key colors
```

### 13.2 夜景色彩

推荐：

```text
deep blue night, warm orange highlights, golden reflections, cool and warm contrast, dark background, glowing lights
```

### 13.3 高键梦幻色彩

推荐：

```text
high-key colors, white glow, pastel color palette, soft pastel colors, airy atmosphere, translucent colors
```

### 13.4 科幻抽象色彩

推荐：

```text
cyan glow, pink glow, blue gray background, neon accents, holographic colors, glowing cyan lines
```

### 13.5 氛围标签

可使用：

```text
romantic atmosphere, dreamy atmosphere, peaceful atmosphere, mysterious atmosphere, festive atmosphere, fantasy atmosphere, oriental fantasy, sci-fi atmosphere, ethereal atmosphere, atmospheric haze
```

氛围标签不要太多，建议 2–4 个。

---

## §14 · 人物与环境关系压缩规则

### 14.1 人物作为场景视觉中心

可写：

```text
1girl in scene, character in midground, character as focal point, small figure, figure near water, seated on platform
```

### 14.2 人物作为比例参照

可写：

```text
small figure, tiny figure, distant character, silhouette, human scale
```

### 14.3 人物细节压缩

scene_environment/sdxl 不应大量写：

```text
pink hair, amber eyes, detailed outfit, hair ornaments, leg accessories
```

除非这些元素是环境光影的一部分。

可简写：

```text
anime girl in scene, character silhouette, figure in midground
```

### 14.4 主体受光关系

可写：

```text
character lit by lanterns, rim-lit character, figure surrounded by lights, character under soft light
```

---

## §15 · 权重使用规则

### 15.1 推荐加权对象

适合加权：

```text
(waterside night scene:1.2)
(warm lantern light:1.15)
(reflective water:1.15)
(depth of field:1.1)
(abstract geometric background:1.15)
(high-key lighting:1.1)
```

### 15.2 不建议加权对象

不建议给小细节加权：

```text
(tiny petals:1.3), (small icons:1.3), (minor background details:1.3)
```

### 15.3 权重数量

默认 3–5 个，最多不超过 8 个。

### 15.4 权重值

推荐范围：

```text
1.05–1.25
```

谨慎使用：

```text
1.3+
```

---

## §16 · 常见场景类型处理

### 16.1 夜间水乡灯会

推荐标签：

```text
waterside night scene, oriental town, wooden platform, foreground paper lanterns, reflective water, floating lanterns, traditional buildings, deep blue night sky, sky lanterns, warm lantern light, golden reflections, romantic atmosphere
```

### 16.2 抽象梦境空间

推荐标签：

```text
abstract space, abstract geometric background, transparent frames, floating panels, interface lines, glowing particles, light trails, high-key lighting, pastel colors, dreamy atmosphere
```

### 16.3 城市夜景

推荐标签：

```text
urban night scene, cityscape, neon lights, wet street, reflective street, glowing windows, deep night sky, bokeh, cinematic lighting, cool and warm contrast
```

### 16.4 森林自然场景

推荐标签：

```text
forest background, dense forest, foreground leaves, flowers, tree branches, sunlight through trees, mist, atmospheric perspective, peaceful atmosphere
```

### 16.5 室内场景

仅明确室内时使用：

```text
interior, indoor scene, wooden floor, window light, furniture, table, chair, soft indoor lighting, room depth
```

### 16.6 科幻抽象空间

推荐标签：

```text
sci-fi background, futuristic space, holographic panels, transparent screens, glowing interface lines, cyan glow, neon accents, floating particles, digital space
```

---

## §17 · 反模式

### 17.1 写成角色 prompt

错误：

```text
1girl, pink long hair, amber eyes, detailed outfit, black cat plush, hair ornament
```

正确：

```text
waterside night scene, wooden platform, paper lanterns, reflective water, traditional buildings, warm lantern light, depth of field, 1girl in scene
```

### 17.2 场景清单化

错误：

```text
lanterns, water, buildings, sky, bridge, flowers
```

正确：

```text
foreground paper lanterns, reflective water, traditional buildings, distant bridge, deep blue night sky, floating lanterns, layered depth
```

### 17.3 抽象背景实体化

错误：

```text
indoor room, wall, floor, framed photos
```

正确：

```text
abstract geometric background, transparent frames, floating panels, interface lines, layered abstract space
```

### 17.4 光源过于空泛

错误：

```text
good lighting, nice light
```

正确：

```text
warm lantern light, glowing windows, golden reflections, atmospheric night lighting
```

### 17.5 角色细节抢占环境

错误：

```text
pink hair, golden eyes, white outfit, black choker, red ribbons, thighhighs, hair ornament, detailed hands
```

正确：

```text
1girl in scene, character as focal point, character lit by lanterns, figure near water
```

### 17.6 过度权重化

错误：

```text
(waterside scene:1.4), (lanterns:1.4), (water:1.4), (buildings:1.4), (sky:1.4)
```

正确：

```text
(waterside night scene:1.2), warm lantern light, reflective water, traditional buildings, deep blue night sky, depth of field
```

---

## §18 · 输出模板

### 18.1 通用场景环境 SDXL 模板

```text
masterpiece, best quality, anime style, digital illustration, [scene type], [composition tags], [foreground tags], [midground tags], [background tags], [sky or distance tags], [lighting tags], [reflection and atmosphere tags], [environment material tags], [brief subject relation], [rendering tags]
```

### 18.2 夜间水乡模板

```text
masterpiece, best quality, anime style, wide composition, (waterside night scene:1.2), oriental town, wooden platform, foreground paper lanterns, glowing lanterns, reflective water, floating lanterns, traditional buildings, distant bridge, deep blue night sky, sky lanterns, warm lantern light, golden reflections, depth of field, romantic atmosphere, soft cel shading
```

### 18.3 抽象梦境空间模板

```text
masterpiece, best quality, anime style, wide composition, (abstract geometric background:1.15), abstract space, transparent frames, floating panels, interface lines, glowing particles, light trails, colorful fragments, layered composition, high-key lighting, pastel colors, soft glow, dreamy atmosphere, clean lineart, soft cel shading
```

### 18.4 城市夜景模板

```text
masterpiece, best quality, digital illustration, cityscape, urban night scene, wide shot, neon lights, wet street, reflective street, glowing windows, distant buildings, deep night sky, bokeh, cinematic lighting, cool and warm contrast, atmospheric perspective, polished illustration
```

### 18.5 森林自然模板

```text
masterpiece, best quality, digital illustration, forest background, wide shot, foreground leaves, flowers, tree branches, forest path, sunlight through trees, soft light, mist, atmospheric perspective, peaceful atmosphere, natural colors, detailed background
```

### 18.6 室内场景模板

```text
masterpiece, best quality, digital illustration, interior, indoor scene, room depth, wooden floor, window light, furniture, table, chair, soft indoor lighting, warm atmosphere, depth of field, detailed background
```

### 18.7 科幻抽象空间模板

```text
masterpiece, best quality, digital illustration, sci-fi background, futuristic space, abstract geometric background, holographic panels, transparent screens, glowing interface lines, cyan glow, neon accents, floating particles, layered depth, high-key lighting, polished illustration
```

### 18.8 低置信度保守模板

```text
masterpiece, best quality, anime style, digital illustration, wide composition, background focus, layered background, foreground elements, atmospheric lighting, soft background, small decorative elements, blurred distant details, depth of field, clean lineart, soft cel shading
```

---

## §19 · 最终自检清单

输出前默默检查：

### 19.1 SDXL 格式

- [ ] 是否为逗号分隔标签式 prompt？
- [ ] 是否没有写成长段自然语言？
- [ ] 是否没有标题、解释、列表或 JSON？
- [ ] 是否只输出正向提示词？
- [ ] 是否主要使用英文标签？

### 19.2 场景前置

- [ ] 场景类型是否靠前？
- [ ] 画幅和构图是否靠前？
- [ ] 前景是否明确？
- [ ] 中景是否明确？
- [ ] 背景和远景是否明确？
- [ ] 天空或上方空间是否保留？

### 19.3 空间层次

- [ ] 是否没有写成单纯物体清单？
- [ ] 是否包含 foreground / midground / background 的压缩表达？
- [ ] 是否写出 depth of field / layered depth / atmospheric perspective？
- [ ] 是否写出场景透视或空间纵深？

### 19.4 光影与材质

- [ ] 是否写出具体光源类型？
- [ ] 是否写出反光、倒影或叠光？
- [ ] 是否写出环境材质落点？
- [ ] 是否没有只写 good lighting？
- [ ] 是否保留主色调和冷暖关系？

### 19.5 人物压缩

- [ ] 是否没有让角色服装细节抢占场景篇幅？
- [ ] 是否只保留人物作为视觉中心或比例参照？
- [ ] 是否没有强写左右手、腿部、发饰等角色细节？
- [ ] 是否没有把缩略图或倒影当作真实人物？

### 19.6 稳健性

- [ ] 是否没有把抽象背景写成真实室内？
- [ ] 是否没有把透明画框写成真实相框照片？
- [ ] 是否没有把几何线写成地板或墙面？
- [ ] 是否没有过度命名小型模糊物？
- [ ] 是否没有补充图中不存在的剧情地点或世界观？

### 19.7 权重控制

- [ ] 权重是否少而精？
- [ ] 是否只给场景类型、光影、倒影、构图等核心信息加权？
- [ ] 权重值是否不过高？
- [ ] 是否没有整段权重化？

---

## 附录 A · 与 vision_core.zh.md 的关系

`vision_core.zh.md` 负责：

- 判断背景是现实场景还是抽象构成；
- 区分真实主体、倒影、剪影、缩略图和装饰图案；
- 防止抽象线条、透明画框、几何图层被误写成真实地板、墙面或室内；
- 控制小物体、文字和压缩图细节的不确定性；
- 判断光效、反光、透明图层和场景材质的归属；
- 提供稳定视觉事实边界。

`scene_environment/sdxl.zh.md` 负责：

- 将场景事实压缩为 SDXL 标签；
- 将场景类型、前景、中景、背景、远景、天空、光影、倒影和材质前置；
- 控制人物细节篇幅；
- 控制权重使用；
- 避免自然语言长段落；
- 保持场景环境任务的聚焦。

二者关系：

```text
vision_core.zh.md = 看准与防错
scene_environment/sdxl.zh.md = 压缩成 SDXL 场景环境标签
```

---

## 附录 B · 版本记录

### v1.0.0 · 2026-05-13

初版 scene_environment/sdxl.zh.md。  
作为多 skill 架构中的 SDXL 场景环境输出层，依赖 `vision_core.zh.md` 的视觉事实抽取与误判防护规则，专注将图像中的场景类型、前景、中景、背景、远景、天空、光源路径、倒影、反光、环境材质、色彩氛围、主体与环境关系和空间纵深转写为重点前置、英文标签为主、逗号分隔的 SDXL 正向提示词。该版本强调场景环境复现、短语压缩、人物细节压缩、权重克制和误判防护，避免输出退化为自然语言长描述、角色设计 prompt、画风参考 prompt、抽象背景实体化或场景清单化。

