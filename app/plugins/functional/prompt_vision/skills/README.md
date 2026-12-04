# prompt_vision skills

## 1. 项目定位

本目录用于存放 `prompt_vision` 插件的多 Skill 提示词规则文件。  
该系统用于将输入图像反推为不同目标模型、不同任务方向下可直接使用的正向提示词。

与早期单文件 `skill.zh.md` 不同，新版本采用 **Core + Task + Model** 的多 Skill 架构：

```text
core = 负责看准图像事实，防止误判
task = 负责决定反推重点
model = 负责决定最终提示词语言形态
```

核心目标不是让本地 LLM 机械模仿云端原生反推，而是将反推能力拆成可控、可维护、可扩展的专用模块，使同一张图可以根据不同任务生成不同风格的提示词。

---

## 2. 目录结构

推荐目录结构如下：

```text
skills/
├── README.md
│
├── core/
│   └── vision_core.zh.md
│
└── prompt/
    ├── general/
    │   ├── flux.zh.md
    │   ├── cloud.zh.md
    │   └── sdxl.zh.md
    │
    ├── composition_pose/
    │   ├── flux.zh.md
    │   ├── cloud.zh.md
    │   └── sdxl.zh.md
    │
    ├── style_reference/
    │   ├── flux.zh.md
    │   ├── cloud.zh.md
    │   └── sdxl.zh.md
    │
    ├── character_design/
    │   ├── flux.zh.md
    │   ├── cloud.zh.md
    │   └── sdxl.zh.md
    │
    └── scene_environment/
        ├── flux.zh.md
        ├── cloud.zh.md
        └── sdxl.zh.md
```

其中：

```text
core/vision_core.zh.md
```

是所有输出层共同依赖的视觉事实层。

```text
prompt/{task_type}/{model_type}.zh.md
```

是实际输出层，用于控制任务方向和目标模型语言格式。

---

## 3. Skill 分层说明

### 3.1 Core 层

文件：

```text
core/vision_core.zh.md
```

作用：

- 识别主体数量和主次关系；
- 判断人物姿态、支撑关系、身体重心；
- 防止左右手、左右腿误判；
- 防止衣摆、披帛、飘带误判为袜子或腿部服饰；
- 防止光带、几何线、星芒连接线误判为武器；
- 区分真实背景、抽象背景、画框缩略图、倒影和装饰图案；
- 处理压缩图、低清图、小物体、文字、手指和脚部等低置信度区域；
- 将不确定信息转写为自然、稳健、可生成的视觉事实。

Core 层不负责输出最终提示词，只负责“看准”和“防错”。

---

### 3.2 Prompt 层

Prompt 层位于：

```text
prompt/{task_type}/{model_type}.zh.md
```

作用：

- 根据任务类型选择反推重点；
- 根据目标模型选择表达形式；
- 将 Core 层提供的稳定视觉事实改写为最终可用 prompt。

Prompt 层不应重新推翻 Core 层判断，不应为了追求华丽描述而硬猜不确定细节。

---

## 4. task_type 说明

当前支持 5 种任务类型。

### 4.1 general

路径：

```text
prompt/general/
```

用途：通用图像反推。

适合：

- 用户没有明确偏向；
- 想获得一份完整正向提示词；
- 需要兼顾主体、构图、服装、道具、背景、光影、色彩和画风；
- 作为默认模式使用。

输出特点：

- 不过分偏向姿态、画风、角色或场景；
- 兼顾图像主要视觉事实；
- 适合大多数普通反推需求。

---

### 4.2 composition_pose

路径：

```text
prompt/composition_pose/
```

用途：构图、镜头、人体姿态强化。

适合：

- 用户想复刻构图；
- 用户想复刻人物姿势；
- 用户关注镜头角度、画幅、景别、主体位置；
- 需要强调前景透视、遮挡、视觉引导线；
- 复杂动态姿态、靠坐、半躺、悬浮、斜向构图等场景。

输出重点：

- 画幅比例；
- 景别；
- 机位；
- 主体位置；
- 身体重心；
- 上半身、腰部、腿部方向；
- 手部与道具或线性元素关系；
- 前景遮挡；
- 空间纵深。

---

### 4.3 style_reference

路径：

```text
prompt/style_reference/
```

用途：画风、色彩、材质、光影参考。

适合：

- 用户想复刻画风；
- 用户想做同风格再创作；
- 用户关注线稿、上色、渲染、色彩、光影；
- 用户需要建立风格库；
- 需要弱化具体内容，强化视觉审美。

输出重点：

- 绘画媒介；
- 线稿；
- 上色方式；
- 阴影方式；
- 高光方式；
- 主色调；
- 冷暖关系；
- 材质落点；
- 光效与粒子；
- 商业插画完成度。

---

### 4.4 character_design

路径：

```text
prompt/character_design/
```

用途：角色设计、服装、外观、配件强化。

适合：

- 用户想提取角色设定；
- 用户想生成相同或相似角色；
- 用户关注发型、脸部、眼睛、服装、饰品；
- 需要弱化背景，强化角色本身；
- 角色立绘、角色卡、游戏角色设计、主视觉角色提取。

输出重点：

- 角色数量；
- 角色气质；
- 脸部、眼睛、表情；
- 发型、发色、头饰；
- 上身服装；
- 腰部结构；
- 下身层次；
- 局部配件；
- 主道具或吉祥物；
- 配色逻辑。

---

### 4.5 scene_environment

路径：

```text
prompt/scene_environment/
```

用途：场景环境、空间层次、光影氛围强化。

适合：

- 用户想提取背景；
- 用户想生成类似场景；
- 用户关注前景、中景、背景、远景、天空；
- 夜景、水乡、城市、森林、室内、抽象背景、科幻空间等；
- 角色只是环境中的比例参照或视觉中心。

输出重点：

- 场景类型；
- 前景；
- 中景；
- 背景；
- 远景；
- 天空或上方空间；
- 光源路径；
- 倒影、反光、雾化、空气感；
- 环境材质；
- 色彩氛围。

---

## 5. model_type 说明

当前支持 3 种目标模型类型。

### 5.1 flux

路径示例：

```text
prompt/general/flux.zh.md
```

输出形态：

- 中文自然语言；
- 单段正向提示词；
- 比 cloud 更紧凑；
- 比 sdxl 更自然；
- 适合 FLUX 对自然语言的理解方式。

特点：

- 强调自然句；
- 不使用标签堆栈；
- 不使用大量权重括号；
- 适合描述空间关系、遮挡关系和画面结构；
- 输出通常控制在 250–500 字左右。

适合：

- FLUX 模型；
- 需要自然语言 prompt 的本地工作流；
- 用户想要稳定、可读、可编辑的中文提示词。

---

### 5.2 cloud

路径示例：

```text
prompt/general/cloud.zh.md
```

输出形态：

- 中文导演式长提示词；
- 描述更完整；
- 更接近云端原生图像模型的理解方式；
- 适合 GPT-Image、Imagen、Midjourney 类长文本理解能力较强的模型。

特点：

- 画面调度感强；
- 可以写前景、中景、背景、光影路径；
- 可以适度使用商业插画、美术指导式描述；
- 不写成标签堆栈；
- 输出通常控制在 400–700 字左右。

适合：

- 云端图像模型；
- 高质量图像复刻；
- 复杂场景；
- 角色主视觉；
- 导演式提示词生成。

---

### 5.3 sdxl

路径示例：

```text
prompt/general/sdxl.zh.md
```

输出形态：

- 英文标签和英文短语为主；
- 逗号分隔；
- 重点前置；
- 可少量使用权重；
- 适合 SDXL、ComfyUI、WebUI、A1111、Fooocus 等工作流。

特点：

- 不写自然语言长段落；
- 不写中文说明；
- 主体、风格、构图、光影靠前；
- 标签短、密度高；
- 权重克制；
- 输出通常控制在 120–260 英文词或等量标签。

适合：

- SDXL checkpoint；
- LoRA 工作流；
- 标签式提示词；
- 需要更强可控性的本地生成。

---

## 6. 参数映射建议

插件侧建议使用以下参数：

```text
task_type:
  general
  composition_pose
  style_reference
  character_design
  scene_environment

model_type:
  flux
  cloud
  sdxl

language:
  zh
```

示例：

```json
{
  "image_path": "/path/to/image.png",
  "task_type": "character_design",
  "model_type": "flux",
  "language": "zh",
  "llm_config_id": "vision_model"
}
```

---

## 7. 旧参数兼容建议

如果旧版插件或前端仍使用 `prompt_style`，建议兼容映射如下：

```text
prompt_style = panoramic        → task_type = general
prompt_style = composition_pose → task_type = composition_pose
prompt_style = style_detail     → task_type = style_reference
```

如果未提供 `task_type`，可默认：

```text
task_type = general
```

如果未提供 `model_type`，可默认：

```text
model_type = flux
```

如果未提供 `language`，可默认：

```text
language = zh
```

---

## 8. Skill 加载逻辑建议

推荐加载顺序：

```text
1. 加载 core/vision_core.zh.md
2. 加载 prompt/{task_type}/{model_type}.zh.md
3. 将两者拼接后注入 LLM system prompt
4. 用户输入图像和反推要求
5. LLM 输出最终 prompt
```

伪代码：

```python
core_skill = read("skills/core/vision_core.zh.md")
prompt_skill = read(f"skills/prompt/{task_type}/{model_type}.zh.md")

system_prompt = core_skill + "\n\n" + prompt_skill
```

如果目标文件不存在，应返回明确错误或回退到默认：

```text
prompt/general/flux.zh.md
```

如果新多 Skill 目录不存在，可兼容旧版：

```text
skill.zh.md
skill.en.md
```

---

## 9. 推荐输出行为

### 9.1 flux 输出

只输出一段中文自然语言正向提示词。

示例形态：

```text
高精度日系二次元数字插画，横向宽幅构图，单人少女位于画面中央偏左……
```

不要输出标题、分析、列表、负向提示词。

---

### 9.2 cloud 输出

只输出一段中文导演式正向提示词。

示例形态：

```text
高精度日系二次元数字插画，16:9 横向宽幅构图，画面以单人少女角色为视觉中心……
```

可以更长、更完整，但不要写成审计报告或剧情设定。

---

### 9.3 sdxl 输出

只输出一段英文逗号分隔正向提示词。

示例形态：

```text
masterpiece, best quality, anime style, 1girl, solo, character focus, pink long hair, amber eyes, fantasy outfit, soft cel shading
```

不要输出中文解释，不要输出负向提示词，不要换成自然语言长句。

---

## 10. 组合使用策略

同一张图可以根据用户目的选择不同 skill。

### 10.1 默认反推

```text
task_type = general
model_type = flux
```

适合大多数普通图片反推。

---

### 10.2 云端高质量反推

```text
task_type = general
model_type = cloud
```

适合需要完整导演式提示词的云端模型。

---

### 10.3 SDXL 标签反推

```text
task_type = general
model_type = sdxl
```

适合 ComfyUI、WebUI、本地 SDXL 工作流。

---

### 10.4 姿态复刻

```text
task_type = composition_pose
model_type = flux / cloud / sdxl
```

适合用户说：

- 复刻这个构图；
- 保持这个姿势；
- 参考这个镜头；
- 重点写人物姿态；
- 强化前景透视。

---

### 10.5 画风参考

```text
task_type = style_reference
model_type = flux / cloud / sdxl
```

适合用户说：

- 提取画风；
- 同风格再创作；
- 不要照搬角色；
- 重点写色彩和渲染；
- 参考这个插画质感。

---

### 10.6 角色设计

```text
task_type = character_design
model_type = flux / cloud / sdxl
```

适合用户说：

- 提取角色设定；
- 生成类似角色；
- 保留角色服饰；
- 重点写人物外观；
- 做角色立绘 prompt。

---

### 10.7 场景环境

```text
task_type = scene_environment
model_type = flux / cloud / sdxl
```

适合用户说：

- 提取背景；
- 只要场景；
- 复刻这个环境；
- 写场景 prompt；
- 不重点写人物。

---

## 11. 多 Skill 组合建议

插件默认一次只选择一个 task_type。  
如果未来需要组合多个任务，可采用以下方式：

### 11.1 串行生成

先生成一个主 prompt，再用另一个 skill 改写。

示例：

```text
character_design/cloud → style_reference/cloud
```

用途：先提取角色，再增强画风。

---

### 11.2 双输出模式

一次输出两个版本：

```text
general/flux
composition_pose/flux
```

用途：给用户同时提供通用版和姿态强化版。

插件当前若未实现多输出，不建议默认启用。

---

### 11.3 主从融合

以一个 task 为主，另一个 task 作为补充约束。

示例：

```text
主：character_design/flux
辅：style_reference/flux
```

用途：角色复现时保留画风。

该模式需要插件额外实现，不属于当前基础架构必需功能。

---

## 12. 文件命名规范

所有 Skill 文件建议遵守：

```text
{model_type}.zh.md
```

例如：

```text
flux.zh.md
cloud.zh.md
sdxl.zh.md
```

目录名使用 task_type：

```text
general
composition_pose
style_reference
character_design
scene_environment
```

Core 文件：

```text
vision_core.zh.md
```

不要使用：

```text
Flux.md
sd-xl.md
style-ref.md
通用.md
```

以免插件路径匹配失败。

---

## 13. Front Matter 规范

每个 Skill 文件顶部应包含 YAML Front Matter。

示例：

```yaml
---
skill_id: prompt_vision_general_flux
language: zh
plugin_name: prompt_vision
skill_type: prompt
task_type: general
target_model: flux
requires_core: prompt_vision_core
description: 将图像视觉事实转写为适合 FLUX 模型的通用自然语言正向提示词
version: 1.0.0
last_updated: 2026-05-13
priority: 1.0
---
```

Core 文件示例：

```yaml
---
skill_id: prompt_vision_core
language: zh
plugin_name: prompt_vision
skill_type: core
description: 图像反推提示词系统的核心视觉事实抽取与误判防护规则
version: 1.0.0
last_updated: 2026-05-13
priority: 1.0
---
```

---

## 14. 插件侧建议校验项

插件执行前建议校验：

```text
task_type 是否存在
model_type 是否存在
language 是否支持
core 文件是否存在
prompt 文件是否存在
image_path / image_url / dataUrl 是否有效
llm_config_id 是否可用
```

推荐错误提示：

```text
未找到 skill 文件：skills/prompt/{task_type}/{model_type}.zh.md
```

推荐回退策略：

```text
优先加载指定 skill
失败后回退 prompt/general/flux.zh.md
再失败后回退旧版 skill.zh.md
```

---

## 15. 输出质量要求

所有 Skill 的最终输出都应满足：

- 不暴露分析过程；
- 不输出审计报告；
- 不输出“无法判断、疑似、可能”等过多不确定词；
- 不编造图中不存在的内容；
- 不强行指定不稳定的左右手和左右腿；
- 不把光带写成武器；
- 不把衣摆写成袜子；
- 不把抽象背景写成真实室内；
- 不把缩略图、剪影、倒影当作真实主体；
- 不写负向提示词，除非用户明确要求；
- 不使用与目标模型不匹配的表达格式。

---

## 16. 模型差异总结

### 16.1 FLUX

```text
关键词：自然语言、单段中文、结构清晰、不要标签堆栈
```

适合：

- 画面描述；
- 构图关系；
- 光影和空间层次；
- 本地自然语言 prompt。

---

### 16.2 Cloud

```text
关键词：导演式、长文本、完整画面调度、云端原生风格
```

适合：

- 高质量云端模型；
- 复杂角色场景；
- 商业插画；
- 完整图像复刻。

---

### 16.3 SDXL

```text
关键词：英文标签、逗号分隔、重点前置、权重克制
```

适合：

- 本地 SDXL；
- ComfyUI；
- WebUI；
- LoRA；
- 标签式工作流。

---

## 17. 当前版本文件清单

### Core

```text
core/vision_core.zh.md
```

### General

```text
prompt/general/flux.zh.md
prompt/general/cloud.zh.md
prompt/general/sdxl.zh.md
```

### Composition Pose

```text
prompt/composition_pose/flux.zh.md
prompt/composition_pose/cloud.zh.md
prompt/composition_pose/sdxl.zh.md
```

### Style Reference

```text
prompt/style_reference/flux.zh.md
prompt/style_reference/cloud.zh.md
prompt/style_reference/sdxl.zh.md
```

### Character Design

```text
prompt/character_design/flux.zh.md
prompt/character_design/cloud.zh.md
prompt/character_design/sdxl.zh.md
```

### Scene Environment

```text
prompt/scene_environment/flux.zh.md
prompt/scene_environment/cloud.zh.md
prompt/scene_environment/sdxl.zh.md
```

---

## 18. 推荐默认值

如果用户没有指定任务和模型：

```text
task_type = general
model_type = flux
language = zh
```

如果用户明确说“云端模型”“GPT-Image”“原生反推”“导演式”：

```text
model_type = cloud
```

如果用户明确说“SDXL”“ComfyUI”“WebUI”“标签”“tag”：

```text
model_type = sdxl
```

如果用户明确说“构图”“姿态”“动作”“镜头”：

```text
task_type = composition_pose
```

如果用户明确说“画风”“风格”“渲染”“色彩”“材质”：

```text
task_type = style_reference
```

如果用户明确说“角色”“服装”“设定”“立绘”“人物外观”：

```text
task_type = character_design
```

如果用户明确说“场景”“背景”“环境”“空间”“夜景”：

```text
task_type = scene_environment
```

---

## 19. 版本记录

### v1.0.0 · 2026-05-13

建立 `prompt_vision` 多 Skill 架构说明文档。  
该版本将原单体反推 Skill 拆分为 `core + prompt task + target model` 三层结构，支持 `general / composition_pose / style_reference / character_design / scene_environment` 五类任务，以及 `flux / cloud / sdxl` 三类目标模型。文档明确了目录结构、加载逻辑、参数映射、旧参数兼容、输出契约、模型差异、任务选择策略和当前文件清单。