# Blueprint to Flux Prompt Plugin

将 Visual Blueprint IR 转写为 FLUX 可消费的自然语言 prompt。

## 元信息

- **name**: `blueprint_to_flux`
- **display_name**: 蓝图→FLUX 自然语言提示词
- **category**: `plugin`
- **tags**: `["蓝图", "Translator", "FLUX", "AI绘画"]`

## 输入端口

| 字段 | 类型 | 必填 | 默认值 | 描述 |
|---|---|---|---|---|
| `visual_blueprint` | json | ✅ | — | Visual Blueprint IR v1.0 |
| `llm_config_id` | enum (动态) | — | `""` | LLM 配置 |
| `task_mode_override` | enum | — | `""` | 覆盖蓝图 task_mode（空表示继承） |
| `language` | enum | — | `"zh"` | 输出语言 |
| `enable_post_check` | boolean | — | `True` | 启用风险词扫描 |

## 输出端口

| 字段 | 类型 | 描述 |
|---|---|---|
| `prompt` | text | 生成的提示词 |

## CLI 用法

```bash
python -m app.plugins.functional.blueprint_to_flux.plugin --json '{
  "visual_blueprint": {...},
  "language": "zh"
}'
```

## 开发状态

- [x] Phase 1: 骨架（plugin.py + schemas.py + 测试骨架）
- [x] Phase 2: IR 副本 + core 拷贝
- [x] Phase 5: 核心逻辑实现（flux_translator skill + execute 管线）
- [x] Phase 6: 集成测试（工作流 B: Vision→Flux）

## 权威文档

- [node_io_contract.md](../node_io_contract.md) §4 — 本节点 IO 契约
- [visual_blueprint_system_plan.md](../visual_blueprint_system_plan.md) §8.2 — Translator 职责
