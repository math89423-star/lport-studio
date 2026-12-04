---
skill_id: prompt_vision_composition_pose_sdxl
language: zh
plugin_name: prompt_vision
skill_type: prompt
task_type: composition_pose
target_model: sdxl
requires_core: prompt_vision_core
description: 将图像视觉事实转写为适合 SDXL 模型的构图、镜头、人体姿态与空间透视强化型标签式正向提示词
version: 1.0.0
last_updated: 2026-05-13
priority: 1.0
---

# composition_pose/sdxl.zh.md

## §0 · Skill 定位

### 0.1 目标

本 skill 用于将图像中的稳定视觉事实转写为适合 **SDXL 模型** 使用的构图姿态强化型正向提示词。

它的核心目标不是完整描述画风、角色设定或场景环境，而是将参考图中的构图、镜头、主体位置、人体姿态、四肢方向、前景透视、遮挡关系和视觉引导线压缩成 SDXL 更容易响应的标签式 prompt。

本 skill 重点强化：

- 画幅比例；
- 景别；
- 镜头角度；
- 主体位置；
- 主体占比；
- 画面重心；
- 构图类型；
- 人体姿态；
- 身体重心；
- 头部、肩部、腰部、腿部方向；
- 手部与道具或线性元素关系；
- 前景透视；
- 遮挡关系；
- 视觉引导线；
- 空间纵深。

### 0.2 使用场景

适用于：

- SDXL 构图复刻；
- 人体姿态强化；
- 动态角色图反推；
- 斜向构图反推；
- 靠坐、半躺、悬浮、跳跃等姿态反推；
- 前景透视和遮挡关系强化；
- 角色主视觉构图提取；
- ComfyUI / WebUI / A1111 / Fooocus 等 SDXL 工作流；
- 将自然语言反推压缩为姿态构图标签。

不适合作为：

- FLUX 自然语言构图 prompt；
- cloud 导演式构图 prompt；
- 纯画风参考 prompt；
- 纯角色设定 prompt；
- 纯场景环境 prompt；
- 图像审计报告；
- 艺术评论。

---

## §1 · 输入依赖

### 1.1 依赖 Core Skill

本 skill 默认已经加载或继承 `vision_core.zh.md` 的核心规则，包括：

- 姿态与支撑判断；
- 手部和左右方向保守判断；
- 服装归属规则；
- 道具归属规则；
- 线性元素归属规则；
- 抽象背景与真实空间判断；
- 小物体、文字和压缩图低置信度策略；
- 光影与材质基础识别；
- 去审计化原则。

本 skill 不重新判断全部视觉事实，只负责将稳定构图和姿态事实压缩为 SDXL 标签式 prompt。

### 1.2 输入可能来自两种形式

#### 形式一：直接图像输入

模型直接读取图像，并结合 `vision_core.zh.md` 与本 skill 生成最终 SDXL 构图姿态 prompt。

#### 形式二：视觉事实中间稿

上游模型或 core skill 已经生成视觉事实，本 skill 将其改写为构图姿态强化型 SDXL prompt。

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
- 自然语言长段落。

### 2.2 输出语言

最终 prompt 默认以 **英文标签和英文短语为主**，因为大多数 SDXL 模型、Checkpoint、LoRA 和姿态构图相关语义更适配英文标签。

推荐形式：

```text
masterpiece, best quality, anime style, 1girl, solo, dynamic diagonal composition, medium shot, tilted body, flowing hair, foreground perspective, translucent light ribbons, depth of field
```

不推荐形式：

```text
高精度日系二次元插画，画面中人物沿对角线展开，身体向右侧倾斜……
```

### 2.3 输出长度

默认长度：

```text
100–240 英文词或等量标签
```

复杂构图可扩展到 260–300 词，但不应堆叠无效细节。

### 2.4 权重形式

允许对构图和姿态核心词使用少量权重：

```text
(dynamic diagonal composition:1.25), (foreground perspective:1.2), (floating pose:1.15), (wide composition:1.1)
```

默认权重数量不超过 5 个。

禁止整段大量权重化。

---

## §3 · SDXL 构图姿态提示词原则

### 3.1 构图和姿态必须前置

composition_pose/sdxl 的核心不同于 general/sdxl。  
在本 skill 中，构图和姿态必须放在主体之后、服装之前。

推荐顺序：

```text
quality tags →
style tags →
subject →
composition →
camera / shot →
pose →
body direction →
limbs / hands →
foreground perspective →
visual guiding lines →
simplified outfit →
background →
lighting / rendering
```

### 3.2 不要让服装和画风挤占姿态

错误倾向：

```text
masterpiece, best quality, 1girl, pink hair, detailed outfit, metal ornaments, ribbons, beautiful clothes, abstract background, soft lighting
```

问题：主体和服装有了，但姿态构图不足。

更适合本 skill：

```text
masterpiece, best quality, anime style, 1girl, solo, (dynamic diagonal composition:1.2), medium shot, tilted body, upper body leaning, legs extended, flowing hair, foreground perspective, light ribbons as leading lines, layered outfit, abstract background
```

### 3.3 用短语表达姿态，不写长句

错误：

```text
the girl is leaning backward slightly while her legs extend toward the lower right corner and the ribbons move across the foreground
```

正确：

```text
leaning back pose, legs extended, diagonal body line, foreground ribbons, dynamic motion, leading lines
```

### 3.4 不确定细节用宽泛姿态标签

如果左右手、左右腿、手指或脚部不明确，不要写：

```text
left hand on chest, right hand holding sword, left leg bent, right leg stretched
```

应写：

```text
one hand near body, hand near light trail, legs partially covered, layered lower body, obscured hands
```

---

## §4 · 信息优先级

### 4.1 必须优先保留

1. 主体数量；
2. 主体类型；
3. 构图类型；
4. 画幅和景别；
5. 主体位置；
6. 人体整体姿态；
7. 身体方向；
8. 重心或动态趋势；
9. 四肢方向；
10. 手部与道具或线性元素关系；
11. 前景透视；
12. 遮挡关系；
13. 视觉引导线；
14. 背景是否现实或抽象；
15. 基础光影与画风。

### 4.2 应简要保留

- 发型发色；
- 眼睛和表情；
- 服装大形；
- 主道具；
- 光带、飘带、长发；
- 背景大类；
- 主色调。

### 4.3 可压缩或省略

- 复杂纹样；
- 小饰品；
- 细小金属扣；
- 具体手指；
- 不清楚的鞋履；
- 远景小图案；
- 小型文字；
- 背景缩略图内容；
- 过多材质词。

---

## §5 · 推荐标签顺序

### 5.1 标准顺序

```text
masterpiece, best quality,
anime style / digital illustration,
1girl / solo / subject type,
wide composition / vertical composition / medium shot,
(dynamic diagonal composition:1.2) / centered composition / foreground perspective,
pose tags,
body direction tags,
limb and hand relation tags,
leading line tags,
hair motion tags,
simplified outfit tags,
foreground / background tags,
lighting tags,
rendering tags
```

### 5.2 推荐完整结构

```text
masterpiece, best quality, anime style, 1girl, solo, character focus,
[composition tags],
[camera and shot tags],
[pose tags],
[body direction tags],
[limb relation tags],
[foreground perspective tags],
[visual guiding line tags],
[hair and clothing motion tags],
[simplified outfit tags],
[background tags],
[lighting and rendering tags]
```

---

## §6 · 构图标签规则

### 6.1 画幅与景别标签

可使用：

```text
wide composition, 16:9, horizontal composition, vertical composition, square composition, medium shot, close-up, upper body, half body, full body, long shot, character focus
```

如果画幅明显是横向宽幅，优先写：

```text
wide composition, horizontal composition
```

若用于模型可能不支持 “16:9” 强控制，可以保留：

```text
wide composition
```

### 6.2 镜头和视角标签

可使用：

```text
front view, side view, three-quarter view, back view, low angle, high angle, eye level, slight low angle, slight high angle, close perspective, wide-angle perspective, foreground perspective
```

证据不足时不要强写：

```text
low angle, high angle
```

可写：

```text
eye level, foreground perspective, dynamic perspective
```

### 6.3 构图类型标签

可使用：

```text
centered composition, rule of thirds, diagonal composition, dynamic diagonal composition, asymmetrical composition, radial composition, circular composition, layered composition, foreground framing, depth composition, poster composition
```

对动态角色图，常用：

```text
(dynamic diagonal composition:1.2), asymmetrical composition, layered composition, motion lines
```

### 6.4 主体位置标签

可使用：

```text
centered subject, subject on left, subject on right, off-center composition, character centered, character on left, character on right, foreground character, midground character
```

不要过度精确写像素级位置。

---

## §7 · 人体姿态标签规则

### 7.1 常见整体姿态标签

可使用：

```text
standing pose, sitting pose, leaning pose, reclining pose, floating pose, jumping pose, crouching pose, kneeling pose, running pose, twisting pose, dynamic pose, relaxed pose, tilted pose
```

如果图像是动态倾斜但承重点不清，可写：

```text
dynamic pose, tilted body, floating feeling
```

不要强写 standing。

### 7.2 斜向动态姿态

可使用：

```text
dynamic pose, diagonal body line, tilted body, upper body leaning, body twist, legs extended, flowing motion, motion lines, dynamic angle
```

推荐组合：

```text
(dynamic diagonal composition:1.2), dynamic pose, tilted body, diagonal body line, flowing motion
```

### 7.3 靠坐与半躺姿态

可使用：

```text
sitting pose, leaning back, reclining pose, seated on edge, legs extended, relaxed posture, foreground legs, supported pose
```

如果支撑关系可见：

```text
seated on wooden platform, leaning on railing
```

支撑不明确时不要硬写：

```text
hand supporting body
```

可写：

```text
leaning back pose, seated pose, supported by background structure
```

### 7.4 悬浮姿态

可使用：

```text
floating pose, weightless pose, floating body, hair floating, floating ribbons, no ground contact, dreamy floating
```

抽象背景中常用：

```text
floating pose, weightless feeling, abstract space, floating light ribbons
```

### 7.5 四肢方向标签

可使用：

```text
arms extended, one arm raised, one hand near body, hand near face, hand near chest, hand near light trail, legs extended, bent knees, lower body partially hidden, legs partially covered
```

左右不明确时不要写：

```text
left hand, right hand, left leg, right leg
```

使用：

```text
one hand, other hand, foreground leg, lower body, legs partially hidden
```

---

## §8 · 手部、道具与线性元素标签规则

### 8.1 手部动作标签

可使用：

```text
one hand near body, hand near face, hand near chest, hand near light trail, hand partly hidden, hands partially obscured, arm extended, arm crossing body
```

只有明确时才写：

```text
holding umbrella, holding book, holding lantern, holding staff, holding weapon
```

### 8.2 道具关系标签

明确道具可写：

```text
paper umbrella, open umbrella, lantern, book, staff, sword, guitar, plush toy, floating mascot
```

武器必须证据明确。

如果只是线性发光元素，不写 weapon，写：

```text
light trail, glowing line, translucent ribbon, energy ribbon, decorative line, visual leading line
```

### 8.3 光带、飘带、发丝作为构图线

可写：

```text
leading lines, light trails, translucent ribbons, flowing ribbons, flowing hair, motion lines, radial lines, diagonal light trail
```

推荐组合：

```text
translucent light ribbons, leading lines, flowing hair, diagonal motion
```

### 8.4 伞、伞骨和放射构图

如果图中有伞：

```text
open paper umbrella, large umbrella, radial umbrella ribs, umbrella behind character, umbrella as background element, radial composition
```

### 8.5 前景遮挡标签

可写：

```text
foreground object, foreground blur, foreground ribbons, foreground lanterns, foreground perspective, partial obstruction, layered foreground
```

---

## §9 · 服装与外观压缩规则

composition_pose/sdxl 中服装只保留影响轮廓和姿态的内容。

### 9.1 应保留的服装标签

可写：

```text
layered outfit, fantasy outfit, futuristic outfit, kimono-inspired outfit, asymmetrical outfit, flowing skirt, wide sleeves, long sleeves, translucent fabric, waist ribbon, decorative belt, flowing cloth, long ribbons
```

### 9.2 下身和腿部保守标签

如果腿部服饰不清，写：

```text
layered lower outfit, flowing skirt, fabric covering legs, legs partially covered, lower body details, asymmetrical lower outfit
```

不要写：

```text
white thighhighs, black boots, mismatched stockings
```

除非清楚可见。

### 9.3 脚部不清

可写：

```text
feet partially hidden, lower body partially obscured, flowing fabric over legs
```

不要强行写鞋型。

### 9.4 发型作为动势

动态构图中发型很重要，可写：

```text
flowing hair, hair in motion, windblown hair, long hair flowing, hair as motion lines
```

---

## §10 · 背景与空间标签规则

### 10.1 抽象背景

可写：

```text
abstract background, geometric background, abstract space, transparent frames, floating panels, interface lines, star particles, colorful fragments, layered background, dreamy space
```

不要写：

```text
room, floor, wall, indoor
```

除非真实室内证据明确。

### 10.2 场景背景

可写：

```text
night scene, waterside town, wooden platform, reflective water, traditional buildings, floating lanterns, deep blue night sky, cityscape, forest background, interior background
```

### 10.3 空间纵深

可写：

```text
depth of field, layered depth, perspective depth, background blur, foreground blur, atmospheric perspective, deep background
```

### 10.4 前景、中景、背景压缩

可写：

```text
foreground perspective, midground character, blurred background, layered composition, foreground elements
```

不要写成长句。

---

## §11 · 光影与渲染标签规则

### 11.1 光影标签

可使用：

```text
soft lighting, dramatic lighting, high-key lighting, warm lighting, cool lighting, rim light, backlight, glowing light, lantern light, reflective light, light rays, lens flare
```

构图姿态 prompt 中光影不应过多，保留支撑空间和轮廓的光影即可。

### 11.2 色彩标签

可使用：

```text
pastel colors, vivid colors, warm colors, cool colors, pink and cyan palette, deep blue background, orange highlights, cool and warm contrast
```

### 11.3 渲染标签

可使用：

```text
clean lineart, cel shading, soft cel shading, soft gradient shading, polished illustration, detailed illustration, commercial illustration
```

不要过度堆叠画风词，避免覆盖构图重点。

---

## §12 · 权重使用规则

### 12.1 推荐加权对象

优先给以下内容加权：

```text
(dynamic diagonal composition:1.2)
(foreground perspective:1.2)
(floating pose:1.15)
(leaning back pose:1.15)
(radial composition:1.15)
(leading lines:1.15)
```

### 12.2 不建议加权对象

不建议对所有细节加权：

```text
(pink hair:1.3), (eyes:1.3), (small accessories:1.3), (background details:1.3)
```

除非用户明确需要。

### 12.3 权重数量

默认 3–5 个，最多不超过 8 个。

### 12.4 权重值

推荐：

```text
1.05–1.25
```

慎用：

```text
1.3+
```

---

## §13 · 常见图像类型处理

### 13.1 动态角色 + 抽象背景

推荐标签：

```text
dynamic pose, diagonal body line, floating pose, flowing hair, translucent light ribbons, abstract geometric background, leading lines, layered composition
```

### 13.2 靠坐人物 + 场景

推荐标签：

```text
sitting pose, leaning back, seated on edge, legs extended, foreground perspective, wooden platform, depth of field, layered composition
```

### 13.3 手持伞人物

推荐标签：

```text
holding umbrella, open paper umbrella, umbrella behind character, radial umbrella ribs, sitting pose, foreground ribbons, layered composition
```

### 13.4 夜景场景人物

推荐标签：

```text
medium shot, sitting pose, foreground lanterns, warm lantern light, reflective water, depth of field, wide composition
```

### 13.5 悬浮梦幻角色

推荐标签：

```text
floating pose, weightless feeling, hair floating, flowing ribbons, abstract space, high-key lighting, star particles
```

---

## §14 · 反模式

### 14.1 服装和画风压过姿态

错误：

```text
masterpiece, best quality, beautiful anime girl, detailed outfit, shiny accessories, colorful background, soft lighting
```

正确：

```text
masterpiece, best quality, anime style, 1girl, solo, (dynamic diagonal composition:1.2), tilted body, diagonal body line, flowing hair, foreground perspective, translucent ribbons, abstract background
```

### 14.2 写成长句

错误：

```text
the girl is sitting on the edge of a wooden platform while her legs stretch toward the viewer and the lanterns in the foreground create depth
```

正确：

```text
sitting pose, seated on edge, legs extended, foreground perspective, foreground lanterns, depth of field
```

### 14.3 光带误判武器

错误：

```text
holding sword, long weapon, blade, weapon pose
```

正确：

```text
hand near light trail, glowing line, translucent energy ribbon, diagonal light trail, leading lines
```

### 14.4 抽象背景实体化

错误：

```text
indoor floor, wall, room, framed photos
```

正确：

```text
abstract geometric background, transparent frames, floating panels, interface lines, layered background
```

### 14.5 左右硬锁

错误：

```text
left hand on chest, right hand holding weapon, left leg bent, right leg extended
```

正确：

```text
one hand near chest, hand near light trail, legs extended, lower body partially covered
```

### 14.6 姿态错误锁定

错误：

```text
standing pose
```

当角色实际悬浮或靠坐时，应写：

```text
floating pose, weightless pose
```

或：

```text
sitting pose, leaning back, seated on edge
```

---

## §15 · 输出模板

### 15.1 通用构图姿态 SDXL 模板

```text
masterpiece, best quality, anime style, digital illustration, 1girl, solo, character focus, [composition tags], [camera tags], [pose tags], [body direction tags], [limb and hand relation tags], [foreground perspective tags], [leading line tags], [hair motion tags], [simplified outfit tags], [background tags], [lighting tags], clean lineart, soft cel shading
```

### 15.2 斜向动态角色模板

```text
masterpiece, best quality, anime style, 1girl, solo, character focus, (dynamic diagonal composition:1.2), medium shot, tilted body, diagonal body line, upper body leaning, legs extended, flowing hair, translucent light ribbons, leading lines, motion lines, layered outfit, abstract geometric background, soft lighting, clean lineart, soft cel shading
```

### 15.3 靠坐前景透视模板

```text
masterpiece, best quality, anime style, 1girl, solo, sitting pose, seated on edge, leaning back, legs extended, (foreground perspective:1.2), foreground objects, partial obstruction, layered composition, wooden platform, depth of field, soft lighting, clean lineart, soft cel shading
```

### 15.4 悬浮抽象空间模板

```text
masterpiece, best quality, anime style, 1girl, solo, (floating pose:1.2), weightless feeling, tilted body, flowing hair, translucent light ribbons, abstract geometric background, transparent frames, floating panels, star particles, high-key lighting, layered composition, clean lineart, soft cel shading
```

### 15.5 放射状构图模板

```text
masterpiece, best quality, anime style, 1girl, solo, character focus, (radial composition:1.15), centered subject, flowing hair, radiating ribbons, radial lines, large background prop, leading lines, layered outfit, soft lighting, clean lineart, polished illustration
```

### 15.6 夜景靠坐构图模板

```text
masterpiece, best quality, anime style, 1girl, solo, sitting pose, leaning back, seated on wooden platform, legs extended, foreground lanterns, foreground perspective, warm lantern light, reflective water, depth of field, night scene, traditional buildings, wide composition, clean lineart, soft cel shading
```

### 15.7 低置信度保守模板

```text
masterpiece, best quality, anime style, 1girl, solo, character focus, dynamic pose, tilted body, layered composition, flowing hair, partially hidden hands, lower body partially covered, flowing fabric, light trails, abstract background, soft lighting, clean lineart, soft cel shading
```

---

## §16 · 最终自检清单

输出前默默检查：

### 16.1 SDXL 格式

- [ ] 是否为逗号分隔标签式 prompt？
- [ ] 是否没有写成长段自然语言？
- [ ] 是否没有标题、解释、列表或 JSON？
- [ ] 是否只输出正向提示词？
- [ ] 是否主要使用英文标签？

### 16.2 构图前置

- [ ] 构图类型是否靠前？
- [ ] 景别和镜头是否靠前？
- [ ] 主体位置是否明确？
- [ ] 前景透视是否明确？
- [ ] 视觉引导线是否明确？

### 16.3 姿态准确

- [ ] 是否写清 standing / sitting / floating / leaning / reclining 等整体姿态？
- [ ] 是否没有把靠坐写成站立？
- [ ] 是否没有把悬浮写成站立？
- [ ] 是否写出身体倾斜、对角线、腿部延展等关键姿态？
- [ ] 是否没有编造不可见支撑动作？

### 16.4 手部与道具稳健性

- [ ] 是否没有强行写左右手？
- [ ] 是否只有明确证据时写 holding？
- [ ] 是否没有把 light trail / ribbon 写成 sword？
- [ ] 是否用 hand near light trail 等保守表达处理不确定关系？

### 16.5 服装与腿部稳健性

- [ ] 是否没有把衣摆写成袜子？
- [ ] 是否没有强行写不清楚的鞋履？
- [ ] 是否使用 layered lower outfit / fabric covering legs 等稳定标签？
- [ ] 是否没有让服装小细节挤占构图姿态篇幅？

### 16.6 背景稳健性

- [ ] 抽象背景是否写成 abstract geometric background？
- [ ] 是否没有把透明画框写成真实室内相框？
- [ ] 是否没有把几何线写成地板？
- [ ] 是否只保留对空间和构图有用的背景标签？

### 16.7 权重控制

- [ ] 权重是否少而精？
- [ ] 是否只给构图、姿态、透视、引导线等核心信息加权？
- [ ] 权重值是否不过高？
- [ ] 是否没有整段权重化？

---

## 附录 A · 与 vision_core.zh.md 的关系

`vision_core.zh.md` 负责：

- 判断姿态是否可靠；
- 判断支撑关系是否可见；
- 防止靠坐、悬浮、站立误判；
- 防止左右手和左右腿硬锁；
- 防止光带误判武器；
- 防止衣摆误判袜子；
- 防止抽象背景实体化；
- 对低清区域和小物体降级。

`composition_pose/sdxl.zh.md` 负责：

- 将构图和姿态事实压缩为 SDXL 标签；
- 将构图、镜头、主体位置、姿态、前景透视和视觉引导前置；
- 控制权重使用；
- 保持短语化和可生成性。

关系：

```text
vision_core.zh.md = 看准与防错
composition_pose/sdxl.zh.md = 压缩成 SDXL 构图姿态标签
```

---

## 附录 B · 版本记录

### v1.0.0 · 2026-05-13

初版 composition_pose/sdxl.zh.md。  
作为多 skill 架构中的 SDXL 构图姿态输出层，依赖 `vision_core.zh.md` 的视觉事实抽取与误判防护规则，专注将图像中的画幅、景别、镜头、主体位置、构图类型、人体姿态、身体方向、四肢关系、手部与道具关系、前景透视、遮挡、视觉引导线和空间纵深转写为重点前置、英文标签为主、逗号分隔的 SDXL 正向提示词。该版本强调构图姿态复刻、权重克制、短语压缩和误判防护，避免输出退化为自然语言长描述、画风参考、角色设定或审计报告。

