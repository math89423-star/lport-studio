# Prompt Vision

使用 LLM 视觉能力分析图片并生成描述性提示词，是 AI 绘画领域的逆向工程工具。

## 🎯 核心特性

- **模块化架构**：Core、Config、LLM Client、Skill Loader、Image Processor 完全解耦
- **多 Skill 系统**：Core 层负责视觉事实抽取，Prompt 层负责目标格式转写
- **5 种任务类型**：通用描述、构图姿态、画风参考、角色设计、场景环境
- **3 种目标模型**：FLUX、SDXL、Cloud（云端图像模型）
- **防误判体系**：姿态判断、服装归属、道具识别、背景分类、压缩图处理
- **双语支持**：支持中文和英文输出
- **热更新**：Skill 文件支持热更新，无需重启
- **向后兼容**：完全兼容旧版参数（panoramic、style_detail）
- **图片压缩控制**：可选的图片压缩功能，默认不压缩以保证输入质量
- **后处理自检**：自动检测幻觉问题（手指、服装、道具、背景误判）并修正
- **两阶段流程**：可选的两阶段模式，先提取视觉事实卡，再转写为提示词

---

## 📋 架构说明

### 模块化设计

```
plugin.py (插件入口)
    ↓
├── core/config.py          # 配置管理：常量、别名、规范化、LLM 配置
├── core/image_processor.py # 图片处理：编码、压缩、格式转换
├── core/llm_client.py      # LLM 客户端：API 调用、后处理自检、两阶段流程
└── core/skill_loader.py    # Skill 加载器：文件解析、缓存、热更新
```

**设计原则**：
- **单一职责**：每个模块只负责一个明确的功能域
- **依赖注入**：插件通过组合而非继承使用各模块
- **可测试性**：每个模块都可以独立测试
- **可扩展性**：新增功能只需修改对应模块

### 多 Skill 架构

```
┌─────────────────────────────────────────┐
│  Core 层：vision_core.zh.md             │
│  职责：视觉事实抽取 + 防误判             │
│  - 姿态判断（站立/坐姿/靠坐/悬空）       │
│  - 服装归属（防止衣摆误判为袜子）        │
│  - 道具识别（防止光带误判为武器）        │
│  - 背景分类（区分抽象背景与真实空间）    │
│  - 压缩图处理（降低小物体置信度）        │
└─────────────────────────────────────────┘
                    ↓
┌─────────────────────────────────────────┐
│  Prompt 层：{task}_{model}.zh.md        │
│  职责：转写为目标格式                    │
│  - 根据任务类型选择反推重点              │
│  - 根据目标模型选择表达形式              │
│  - 控制输出长度和风格                    │
└─────────────────────────────────────────┘
                    ↓
            最终正向提示词
```

**核心理念**：先看准（Core），再写顺（Prompt）

---

## 🎨 任务类型（task_type）

| 类型 | 说明 | 输出重点 | 适用场景 |
|------|------|---------|---------|
| **general** | 通用描述（原 panoramic） | 兼顾主体、构图、服装、道具、背景、光影、色彩、画风 | 默认模式，大多数反推需求 |
| **composition_pose** | 构图与姿态突出 | 画幅、机位、身体重心、手部动作、前景遮挡、空间纵深 | 复刻构图、保持姿势、参考镜头 |
| **style_reference** | 画风参考 | 线稿、上色、阴影、高光、主色调、材质、光效、渲染 | 提取画风、同风格创作、参考质感 |
| **character_design** | 角色设计 | 发型、脸部、服装、饰品、配色逻辑、角色气质 | 角色设定、生成类似角色、立绘 |
| **scene_environment** | 场景环境 | 前景、中景、背景、远景、光源路径、倒影、空气感 | 提取背景、复刻环境、场景 prompt |

---

## 🖼️ 目标模型（model_type）

| 模型 | 输出形态 | 预期长度 | 特点 | 适用 |
|------|---------|---------|------|------|
| **flux** | 中文自然语言单段 | 250-500字 | 自然句、不用标签堆栈、适合描述空间关系 | FLUX 模型、本地工作流 |
| **cloud** | 中文导演式长提示词 | 400-700字 | 画面调度感强、更完整、商业插画风格 | GPT-Image、Imagen、Midjourney |
| **sdxl** | 英文标签逗号分隔 | 120-260词 | 重点前置、权重克制、标签短密度高 | SDXL、ComfyUI、WebUI、LoRA |

---

## 🚀 使用方法

### 作为节点使用

1. 在管线编辑器中添加 "Prompt Vision" 节点
2. 连接图片输入端口
3. 配置参数：
   - **LLM 配置**：选择要使用的 LLM 配置
   - **任务类型**：选择 general / composition_pose / style_reference / character_design / scene_environment
   - **目标模型**：选择 flux / cloud / sdxl
   - **输出语言**：选择中文或英文
   - **图片压缩**：是否启用图片压缩（默认不压缩）
   - **后处理自检**：是否启用幻觉检测（默认启用）
   - **两阶段模式**：是否使用两阶段流程（默认关闭）
4. 运行管线，获取生成的提示词

### Python 代码调用

```python
import asyncio
from plugin import PromptVisionPlugin

plugin = PromptVisionPlugin()

inputs = {
    'image_path': 'path/to/your/image.jpg',
    'llm_config_id': 'default',
    'prompt_style': 'general',           # 任务类型
    'model_type': 'cloud',               # 目标模型
    'language': 'zh',                    # 输出语言
    'enable_image_resize': False,        # 图片压缩（默认不压缩）
    'enable_post_check': True,           # 后处理自检（默认启用）
    'two_stage_mode': False              # 两阶段模式（默认关闭）
}

context = {'session_id': 'test'}

result = asyncio.run(plugin.execute(inputs, context))
print(result['prompt'])
```

### 高级功能说明

#### 图片压缩控制

默认情况下，插件不会压缩输入图片，以保证最佳的视觉分析质量。如果需要处理大图片或降低 API 调用成本，可以启用压缩：

```python
inputs = {
    'enable_image_resize': True,  # 启用压缩：长边限制 1600px，载荷限制 4MB
}
```

#### 后处理自检

默认启用，自动检测并修正常见的幻觉问题：
- 手指数量错误（六指、手指融合）
- 服装归属错误（衣摆误判为袜子）
- 道具误判（光带误判为武器）
- 背景误判（抽象几何误判为室内）
- 小物体过度具体化

如需禁用：

```python
inputs = {
    'enable_post_check': False,  # 禁用后处理自检
}
```

#### 两阶段流程

适用于需要更精确控制的场景，分两步执行：
1. **阶段 1**：使用 Core Skill 提取视觉事实卡
2. **阶段 2**：使用 Prompt Skill 将事实卡转写为目标格式

```python
inputs = {
    'two_stage_mode': True,  # 启用两阶段模式
}
```

**注意**：两阶段模式会调用 LLM API 两次，耗时和成本会增加。

### 旧参数兼容

```python
# 旧版参数（仍然支持）
'prompt_style': 'panoramic'        # → 自动映射到 'general'
'prompt_style': 'style_detail'     # → 自动映射到 'style_reference'

# 新版参数（推荐）
'prompt_style': 'general'
'prompt_style': 'style_reference'
```

---

## 📝 输入参数

| 参数 | 类型 | 默认值 | 说明 |
|------|------|--------|------|
| image_path | string/dict | - | 输入图片路径、data URL、远程 URL 或前端图片对象（必填） |
| llm_config_id | string | "" | LLM 配置 ID，空则使用激活的配置 |
| prompt_style | enum | "general" | 任务类型：general / composition_pose / style_reference / character_design / scene_environment |
| model_type | enum | "cloud" | 目标模型：flux / sdxl / cloud |
| language | enum | "zh" | 输出语言：zh / en |
| enable_image_resize | boolean | false | 启用图片压缩（默认不压缩以保证质量） |
| enable_post_check | boolean | true | 启用后处理自检（检测幻觉问题） |
| two_stage_mode | boolean | false | 两阶段模式：先提取视觉事实卡，再转写为提示词 |

---

## 📤 输出参数

| 参数 | 类型 | 说明 |
|------|------|------|
| prompt | string | 生成的提示词描述 |

---

## 📚 Skill 文件管理

### 文件结构

```
skills/
├── README.md                                    # 架构说明文档
├── core/
│   └── vision_core.zh.md                        # Core 层：视觉事实抽取
└── prompt/
    ├── general/                                 # 通用描述
    │   ├── general_flux.zh.md
    │   ├── general_cloud.zh.md
    │   └── general_sdxl.zh.md
    ├── composition_pose/                        # 构图姿态
    │   ├── composition_pose_flux.zh.md
    │   ├── composition_pose_cloud.zh.md
    │   └── composition_pose_sdxl.zh.md
    ├── style_reference/                         # 画风参考
    │   ├── style_reference_flux.zh.md
    │   ├── style_reference_cloud.zh.md
    │   └── style_reference_sdxl.zh.md
    ├── character_design/                        # 角色设计
    │   ├── character_design_flux.zh.md
    │   ├── character_design_cloud.zh.md
    │   └── character_design_sdxl.zh.md
    └── scene_environment/                       # 场景环境
        ├── scene_environment_flux.zh.md
        ├── scene_environment_cloud.zh.md
        └── scene_environment_sdxl.zh.md
```

**命名规则**：`{task_type}_{model_type}.{language}.md`

### 热更新机制

- 修改 Skill 文件后，插件会自动检测文件修改时间（mtime）并重新加载
- 无需重启服务
- 支持实时调优提示词

### 加载逻辑

```
1. 尝试加载多 Skill 文件
   ├─ Core: skills/core/vision_core.{lang}.md
   └─ Prompt: skills/prompt/{task}/{task}_{model}.{lang}.md

2. 如果多 Skill 文件不存在
   └─ 回退到 general 目录的对应文件

3. 如果仍然不存在
   └─ 使用内置默认提示词
```

---

## 🛡️ 防误判体系

### Core 层核心规则

| 常见误判 | 错误写法 | 正确写法 |
|---------|---------|---------|
| **姿态** | 靠坐写成站立 | 靠坐在平台边缘，身体微微后仰 |
| **手部** | 手边有物体就写握持 | 手部靠近线性光带 |
| **服装** | 衣摆写成袜子 | 腿部服饰与衣摆交叠 |
| **道具** | 光带写成剑 | 斜向光带、能量线 |
| **背景** | 抽象几何写成室内 | 抽象拼贴背景、界面式线稿 |
| **小物** | 模糊小物强行命名 | 小型装饰物、模糊图案 |

### 核心原则

1. **证据优先**：只把可见内容写成事实
2. **归属优先**：先判断元素属于哪个视觉层
3. **大结构优先**：保留主体、构图、姿态、主色、光影
4. **局部保守**：手指、腿部服饰、脚部、小饰品不强行具体化
5. **自然化输出**：不暴露审计语言（"无法判断、疑似、可能"）

---

## 🧪 测试工具

### simple_test.py - 单次测试

快速测试单个配置组合：

```bash
# 1. 修改配置
TASK_TYPE = "general"
MODEL_TYPE = "cloud"
IMAGE_PATH = r"C:\path\to\image.jpg"

# 2. 运行
cd app/plugins/functional/prompt_vision
python tests/simple_test.py

# 3. 查看结果
# - 控制台：显示配置和完整提示词
# - 文件：tests/test_output.txt
```

### batch_test.py - 批量对比测试

测试多个配置组合，生成对比报告：

```bash
# 1. 修改配置
PRINT_PROMPTS = False  # True=控制台打印，False=只保存文件

# 2. 运行
cd app/plugins/functional/prompt_vision
python tests/batch_test.py

# 3. 查看结果
# - 控制台：显示统计摘要
# - 文件：tests/batch_test_report_YYYYMMDD_HHMMSS.txt（包含所有提示词）
```

**注意**：
- 测试脚本使用 monkey patch 覆盖 LLM 配置获取函数
- 需要在脚本中配置有效的 API 密钥和 base_url
- 批量测试会连续调用 API，注意限流（已设置3秒延迟）

---

## 📊 输出示例

### FLUX（中文自然语言）

```
高精度日系二次元数字插画，横向宽幅构图，单人少女位于画面中央偏左，
身体呈斜向动态姿态，长发、飘带和光带共同拉出从左下到右上的流动动势。
少女拥有粉色长发和琥珀色眼睛，服装以深色为主，结合金属装饰和半透明
布料，下身由腿部服饰、衣摆、飘带交叠出复杂层次...
```

### Cloud（中文导演式）

```
高精度日系二次元数字插画，16:9 横向宽幅构图，画面以单人少女角色为
视觉中心，身体呈优雅的斜向靠坐姿态，重心落在画面中央的装饰性平台边缘。
少女拥有粉色长发，发丝在光线下呈现柔和的渐变，琥珀色眼睛注视画面前方，
表情平静而专注。服装设计复杂精致，以深色调为主...
```

### SDXL（英文标签）

```
masterpiece, best quality, anime style, 1girl, solo, character focus, 
pink long hair, amber eyes, dynamic pose, fantasy outfit, dark colors, 
metal ornaments, transparent fabric, abstract background, colorful ribbons, 
soft cel shading, commercial illustration quality
```

---

## ⚙️ 技术细节

### 模块职责

#### core/config.py
- 常量定义（VALID_LANGUAGES, VALID_MODEL_TYPES, VALID_TASK_TYPES）
- 别名映射（TASK_ALIASES）
- 标签定义（TASK_LABELS_ZH, MODEL_LABELS_ZH）
- 规范化函数（normalize_language, normalize_model_type, normalize_task_type）
- LLM 配置管理（get_llm_config_options, get_llm_config_from_db）

#### core/image_processor.py
- 图片编码（本地路径、data URL、远程 URL、前端对象）
- 图片压缩（长边限制、载荷限制）
- 格式转换（RGBA/LA/P → RGB，必要时转 JPEG）

#### core/llm_client.py
- LLM API 调用（call_api）
- 后处理自检（post_check_hallucination）
- 两阶段流程（execute_two_stage）
- 响应解析（extract_response_text）

#### core/skill_loader.py
- Skill 文件解析（resolve_core_file, resolve_prompt_file）
- 缓存管理（基于 mtime 的热更新）
- 默认提示词（get_default_core_prompt, get_default_task_prompt）
- 旧版兼容（load_legacy_skill_document）

### 图片处理

- **自动编码**：支持本地路径、data URL、远程 URL、前端图片对象
- **载荷控制**：自动压缩到 4MB 以内，长边不超过 1600px
- **格式转换**：RGBA/LA/P 模式自动转 RGB，必要时转 JPEG

### API 调用

- **兼容性**：使用 OpenAI 兼容的 Vision API
- **超时控制**：默认 300 秒超时
- **错误处理**：完善的错误处理和降级机制
- **详细日志**：异常时输出类型、消息和堆栈跟踪

### 缓存机制

- **Skill 文件缓存**：基于 mtime 自动检测更新
- **LLM 配置缓存**：避免重复数据库查询

---

## 📦 依赖要求

- Python 3.10+
- httpx（用于 HTTP 请求）
- Pillow（用于图片处理）
- pydantic（用于数据验证）
- 支持视觉能力的 LLM API（如 GPT-4o、Claude 3.5、Gemini 等）
- 数据库中至少配置一个 LLM

---

## ⚠️ 注意事项

- 图片文件需要存在且可读
- 需要配置有效的 LLM API 密钥
- 大图片可能需要较长处理时间
- API 调用可能产生费用
- 视觉 LLM 对压缩图、模糊图、小物体的识别能力有限
- 批量测试时注意 API 限流，建议设置适当的延迟

---

## 🔧 故障排查

### 常见问题

#### 1. 导入错误：`No module named 'src'`

**原因**：测试脚本的导入路径设置不正确

**解决**：
- 确保从 `app/plugins/functional/prompt_vision` 目录运行测试
- 测试脚本会自动设置正确的 `sys.path`

#### 2. 生成提示词失败（空错误消息）

**原因**：可能是 API 限流或连接问题

**解决**：
- 检查 API 密钥和 base_url 是否正确
- 增加批量测试的延迟时间（已默认设置为3秒）
- 检查网络连接
- 查看详细的错误日志（已添加堆栈跟踪）

#### 3. Skill 文件未找到

**原因**：文件命名不符合规范

**解决**：
- 确保文件命名格式为 `{task_type}_{model_type}.{language}.md`
- 例如：`composition_pose_cloud.zh.md`
- 检查文件是否在正确的目录下

#### 4. Monkey Patch 不生效

**原因**：插件直接导入了函数而非模块

**解决**：
- 插件通过 `config_module.get_llm_config_from_db()` 动态调用，测试脚本的 monkey patch 可正常工作

---

## 🤝 贡献指南

欢迎贡献新的 Skill 文件或改进现有 Skill：

1. 在 `skills/prompt/` 下创建新的任务类型目录
2. 按照命名规范编写 Skill 文件：`{task_type}_{model_type}.{language}.md`
3. 在 `core/config.py` 的 `TASK_ALIASES` 中添加映射（如需要）
4. 运行测试验证效果
5. 提交 PR

---

## 📄 许可证

本插件遵循项目主许可证。
