# Blueprint to SDXL Prompt Plugin

将 Visual Blueprint IR 转写为 SDXL 可消费的英文标签 prompt（强制风险词扫描）。

## 元信息

- **name**: `blueprint_to_sdxl`
- **display_name**: 蓝图→SDXL 标签提示词
- **category**: `plugin`
- **tags**: `["蓝图", "Translator", "SDXL", "AI绘画"]`

## 输入端口

| 字段 | 类型 | 必填 | 默认值 | 描述 |
|---|---|---|---|---|
| `visual_blueprint` | json | ✅ | — | Visual Blueprint IR v1.0 |
| `llm_config_id` | enum (动态) | — | `""` | LLM 配置 |
| `task_mode_override` | enum | — | `""` | 覆盖蓝图 task_mode（空表示继承） |
| `language` | enum | — | `"zh"` | 输出语言 |
| `enable_post_check` | boolean | — | `True` | 启用风险词扫描（SDXL 强制） |

## 输出端口

| 字段 | 类型 | 描述 |
|---|---|---|
| `prompt` | text | 生成的提示词 |

## CLI 用法

```bash
python -m app.plugins.functional.blueprint_to_sdxl.plugin --json '{
  "visual_blueprint": {...},
  "language": "zh"
}'
```

## 开发状态

- [x] Phase 1: 骨架（plugin.py + schemas.py + 测试骨架）
- [x] Phase 2: IR 副本 + core 拷贝
- [x] Phase 5: 核心逻辑实现（sdxl_translator skill + risk_scanner + execute 管线）
- [x] Phase 6: 集成测试（工作流 D: Vision→SDXL，风险扫描与重试验证）

## 权威文档

- [node_io_contract.md](../node_io_contract.md) §4 — 本节点 IO 契约
- [visual_blueprint_system_plan.md](../visual_blueprint_system_plan.md) §8.3 — Translator 职责
