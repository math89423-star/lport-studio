# 静态插件编写规范

本文档是静态插件的**唯一权威契约**。新建插件前、改老插件前都必须读一遍 —— 违反契约会出现：select 漏成文本框、参数无法暴露为端口、类型色标错误、端口连线不兼容等症状。

核心原则：**单跑 IO ≡ 节点图端口 IO**。每个插件既能独立运行（CLI/单测），也能作为节点图节点运行，两条运行面的输入/输出结构必须完全一致。详见记忆《插件路线 - 静态优先 + 双运行面 IO 对等》。

---

## 1. 目录结构

```
app/plugins/
├── base.py                    # PluginBase 基类
├── __init__.py
├── README.md                  # 本文档
├── PLUGIN_TEMPLATE/           # 插件模板
├── builtin_io/                # 内置 IO 参数节点
│   ├── text_input/
│   ├── text_output/
│   ├── image_input/
│   ├── image_output/
│   ├── number_input/
│   ├── slider_input/
│   ├── boolean_input/
│   ├── file_input/
│   ├── json_input/
│   └── json_output/
├── functional/                # 功能插件
│   ├── visual_blueprint_system/  # VBS 蓝图系统（5 节点）
│   ├── blueprint_sanitizer/      # IR 安全审计
│   ├── blueprint_critic/         # IR 质量评估
│   ├── prompt_vision/            # V1 兼容节点
│   └── common/llm/               # 共享 LLM 客户端
└── examples/                  # 示例插件
    ├── hello_world_text/
    └── hello_world_img/
```

每个插件目录结构：
```
<plugin_name>/
├── __init__.py
├── plugin.py          # PluginBase 子类 + Pydantic Input/Output Schema
├── README.md          # 插件自身说明（可选）
└── test_*.py          # 单测（强烈建议）
```

`<plugin_name>` 必须是合法的 Python 模块名（snake_case，无连字符）。

---

## 2. 插件骨架

```python
from pydantic import BaseModel, Field
from typing import Dict, Any
import sys
from pathlib import Path

plugins_path = Path(__file__).parent.parent
if str(plugins_path) not in sys.path:
    sys.path.insert(0, str(plugins_path))

from base import PluginBase, PluginMetadata, PluginParameterConfig


class MyInput(BaseModel):
    """输入 Schema - 每个字段对应一个输入端口/参数"""
    ...


class MyOutput(BaseModel):
    """输出 Schema - 每个字段对应一个输出端口"""
    ...


class MyPlugin(PluginBase):
    @property
    def metadata(self) -> PluginMetadata:
        return PluginMetadata(
            name="my_plugin",              # 唯一标识，snake_case
            display_name="我的插件",         # 中文显示名
            version="1.0.0",
            author="...",
            description="...",
            tags=["tag1", "tag2"],
            category="plugin"              # builtin / plugin / param_schema / workflow_template
        )

    def get_input_schema(self) -> type[BaseModel]:
        return MyInput

    def get_output_schema(self) -> type[BaseModel]:
        return MyOutput

    def get_parameter_config(self) -> Dict[str, PluginParameterConfig]:
        return {
            "field_name": PluginParameterConfig(
                pinnable=True,          # 默认 True，见第 4 节
                importance=5,           # 1-10，影响 UI 折叠/排序
                default_pinned=False    # 是否开箱暴露为端口
            ),
        }

    async def execute(self, inputs: Dict[str, Any], context: Dict[str, Any]) -> Dict[str, Any]:
        """执行逻辑。inputs 已经通过 schema 校验，返回值会通过 output schema 校验"""
        ...
```

---

## 3. 字段声明的 5 条硬规则

这是被踩过坑之后总结出来的红线。系统在 `Plugin.to_dict()` 做了归一兜底，但作者侧按契约写才能语义清晰。

### 3.1 select 字段用 `options`，不是 `"type": "select"`

**错误示例**（会导致前端渲染成文本框 —— 静态插件踩过的坑）：
```python
language: str = Field(
    default="zh",
    json_schema_extra={
        "type": "select",                           # ❌ 不要写
        "options": [{"label":"中文","value":"zh"}]
    }
)
```

**正确写法**：
```python
language: str = Field(
    default="zh",
    description="输出语言",
    json_schema_extra={
        "options": [
            {"label": "中文", "value": "zh"},
            {"label": "English", "value": "en"}
        ]
    }
)
```

`options` 支持两种格式：对象数组 `[{"label","value"}]` 或纯字符串数组 `["a","b","c"]`。推荐对象数组（可写中文 label）。系统会自动把 `options` 归一到 `enum`，前端据此决定 select 控件。

### 3.2 UI 控件提示用 `format`，不是 `"type"`

| 控件 | 正确字段 | 取值 |
|------|---------|------|
| 多行文本 | `format` | `"textarea"` 或 `"multiline"` |
| 文件上传 | `format` | `"file_upload"` |
| 图片上传 | `format` | `"image_upload"` |
| 复选框 | `format` | `"checkbox"`（bool 类型自动判断，一般不用写）|

**不要**把这些值写进 `"type"` 字段。

### 3.3 端口数据类型用 `portType`

影响：端口色标、连线兼容性检查、下游节点能识别的上游输出。

可用值（源：`app/backend/src/domain/plugin/datatypes.py`）：
`text`、`textarea`、`int`、`float`、`number`、`boolean`、`enum`、`image`、`image_path`、`image_array`、`audio`、`video`、`file`、`json`、`vector`、`mask`、`instance`、`task_ref`、`secret`、`any`

示例：
```python
image_path: str = Field(
    description="输入图片路径",
    json_schema_extra={"portType": "image_path"}  # 端口显示为图像色
)
```

### 3.4 Pydantic `type` 保持标准

Pydantic 的 Python 类型注解会自动映射到 JSON Schema `type`。**不要**在 `json_schema_extra` 里覆盖 `"type"` 字段为非标准值（`"select"`、`"textarea"` 等）。标准值只有：`string`、`integer`、`number`、`boolean`、`object`、`array`、`null`。

系统边界虽会把非标准 type 搬到 `format` 兜底，但语义混乱，Review 会驳回。

### 3.5 `json_schema_extra` 不要滥加自定义 key

前端**只消费**这几个 key：`portType`、`options`、`format`、`enum`、`minimum`、`maximum`。其他 key（`hidden`、`readonly` 等）**不会**被前端识别 —— 想要的 UI 效果要通过 `get_parameter_config()` 的 `pinnable` / `default_pinned` / `importance` 控制。

### 3.6 不可逃逸的兜底原则

任何影响任务能否成功、但由插件作者预估的技术参数（输出 token 上限、
超时、重试次数等），**必须**作为可覆盖参数暴露，并通过
`get_parameter_config()` 标记为 `advanced=True`。

**禁止**将这类参数纯硬编码在 `execute()` 内部 —— 否则用户在作者预估失误时
除了改源码别无出路。

**判据**：若该参数的作者预估值错了会导致用户可见的失败或质量下降，就必须
暴露。纯内部实现细节（缓存大小、数组初始容量）继续硬编码，**不要滥用
`advanced` 把一切都暴露成垃圾抽屉**。

关于 `requested_max_tokens` 的取值：

- 任务输出长度可预估 → 配固定值。
- 难以预估 → 可以不配置（系统回退到保守安全默认值 `DEFAULT_REQUESTED_MAX_TOKENS = 32768`），**不要寄望于"无限制"**。

**任何情况下都不存在"无上限"选项。** API 层面不传 `max_tokens` 会退化为
吃满剩余 context，导致成本失控与本地模型卡死。不确定性的正确归宿是
"保守默认值"，而非"敞开成本与延迟"。

---

## 4. `get_parameter_config()` 的约定

### 4.1 `pinnable` 默认给 `True`

**系统设计是：所有参数都允许暴露为端口。** `default_pinned` 控制是否开箱暴露，`pinnable=False` 只用于**参数在端口上真的毫无意义**的极少数情况（例如纯展示只读字段）。

写 `pinnable=False` 的后果：节点卡片上那个 🔌 切换按钮直接消失，用户无法手动把参数暴露出来。这是坏的默认。

| 需求 | 正确配置 |
|------|---------|
| 用户默认要这个端口连线 | `pinnable=True, default_pinned=True` |
| 用户一般在卡片里填，但允许连线覆盖 | `pinnable=True, default_pinned=False` |
| 参数根本不该出现在端口上 | `pinnable=False`（慎用） |

### 4.2 `importance` 用于排序/折叠

1-10 整数，越大越重要。UI 会据此排序参数。常用值：

- `10`：主输入（如 `image_path`、`prompt`）
- `7-9`：次要配置（如 `llm_config_id`、`model_name`）
- `3-6`：风格/语言等可选参数
- `1-2`：调试/高级参数

### 4.3 覆盖率建议

不要求每个字段都写 config，但**强烈建议**所有 input 字段都显式声明一遍 —— 默认值是 `pinnable=True, importance=5, default_pinned=False`，显式写出来便于 Review。

---

## 5. Input / Output Schema 约束

### 5.1 输入字段必须有 `description`

`description` 同时用作前端的 label 和 hover 提示。没写会降级用字段名（英文名），用户体验差。

### 5.2 输出字段必须有 `portType`

否则前端会按 Python 类型推断，容易落到 `any`，导致连线时无法区分语义（比如 `str` 到底是 `text` 还是 `image_path`）。

### 5.3 可选字段给 `default`

```python
style: str = Field(default="detailed", ...)   # 有默认值
```

没有默认值 + 没有 `Optional` 包裹的字段会被 Pydantic 标记为 `required`，前端会加红星，未填时阻止管线运行。

### 5.4 动态选项用 `get_input_schema()` 返回前填充

需要从 DB/其他来源动态拉选项的字段（如 LLM 配置下拉），可以在 `get_input_schema()` 里改写 `model_fields[key].json_schema_extra['options']` 后再返回。**不要**在字段声明时写死空数组然后指望前端自己加载。

参考：`app/plugins/functional/visual_blueprint_system/blueprint_to_cloud/plugin.py` 的 `get_llm_config_options()`。

---

## 6. `execute()` 的约定

### 6.1 `inputs` 已校验

进入 `execute` 时 `inputs` 已通过 input schema 校验。不要再做类型断言或默认值兜底 —— 字段必存在，默认值 Pydantic 已填。

### 6.2 `context` 是执行上下文

包含 `session_id`、`user_id`、`llm_id` 等框架注入的字段。插件**不要**依赖具体 key 存在，用 `.get()` 并处理 None。

### 6.3 返回值必须匹配 output schema

返回值会经 `validate_outputs()` 校验。key 不对、类型不对都会直接抛错中断管线。

### 6.4 异常处理策略

- **业务异常**（输入不合法、上游资源不可用）：抛 `ValueError` / 业务异常，让框架捕获
- **可降级错误**（API 超时后有备选）：捕获并返回带错误信息的 output，不中断管线
- **不要**静默吞异常返回空字符串，这会让上游排查困难

---

## 7. 自检清单（提交前对照）

- [ ] `metadata.name` 是 snake_case、全局唯一
- [ ] 所有输入字段都有 `description`
- [ ] 所有输出字段都有 `portType`
- [ ] select 字段用 `json_schema_extra={"options": [...]}`，**未**在 `type` 里写 `"select"`
- [ ] UI hint 走 `format`，**未**污染 `type`
- [ ] `get_parameter_config()` 中 `pinnable=True` 是默认（除非极端情况）
- [ ] `default_pinned=True` 只给主输入
- [ ] `execute()` 不做重复的输入校验
- [ ] 至少有一个 `test_*.py` 单测，覆盖"单跑"和"execute 调用"两条路径
- [ ] 能独立运行（`python -m app.plugins.<name>.plugin --help` 或类似入口）

---

## 8. 常见坑位速查

| 症状 | 根因 | 解决 |
|------|------|------|
| select 字段渲染成文本框 | 写了 `"type":"select"` 但没 `options`，或前端 `p.enum` 为空 | 写 `options`，删 `"type":"select"` |
| 节点卡片上看不到 🔌 切换按钮 | `pinnable=False` | 改成 `True` |
| 端口色标全灰 | 没写 `portType` | 按第 3.3 节加上 |
| 参数默认暴露但用户不想要 | `default_pinned=True` | 改 `False`，保留 `pinnable=True` |
| 字段前端 label 是英文名 | 没写 `description` | 加上中文 `description` |
| 连线到下游报类型不兼容 | 上游 `portType` 和下游输入类型不匹配 | 对齐 portType，参见 datatypes.py |

---

## 9. 相关文件

- 契约落地：`app/plugins/base.py`（PluginBase）
- 反射产出：`app/backend/src/domain/plugin/manifest.py`（`build_manifest_from_pydantic`）
- 边界归一：`app/backend/src/domain/plugin/entities/plugin.py`（`_normalize_properties`）
- 数据类型：`app/backend/src/domain/plugin/datatypes.py`
- 前端消费：`app/frontend/src/features/pipeline/components/NodeParamForm.vue`（widget/badge 选择逻辑）
- 参考实现：`app/plugins/builtin_io/boolean_input/plugin.py`、`app/plugins/builtin_io/text_input/plugin.py`、`app/plugins/functional/visual_blueprint_system/blueprint_to_cloud/plugin.py`
