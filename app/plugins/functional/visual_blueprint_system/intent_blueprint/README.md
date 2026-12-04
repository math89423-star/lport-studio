# Intent Blueprint Plugin

将用户文字意图转换为 Visual Blueprint IR v1.0。

## 元信息

- **name**: `intent_blueprint`
- **display_name**: 意图蓝图（Intent Blueprint）
- **category**: `plugin`
- **tags**: `["蓝图", "意图", "LLM", "AI绘画"]`

## 输入端口

| 字段 | 类型 | 必填 | 默认值 | 描述 |
|---|---|---|---|---|
| `user_intent_text` | text (textarea) | ✅ | — | 用户文字意图 |
| `llm_config_id` | enum (动态) | — | `""` | LLM 配置 ID |
| `task_mode` | enum | — | `"general"` | 任务模式（5 选 1） |
| `language` | enum | — | `"zh"` | 输出语言 |
| `strict_user_lock` | boolean | — | `True` | 用户原话硬锁 |
| `reference_blueprint` | json | — | `None` | 上游蓝图作为约束（图文协作钩子） |

## 输出端口

| 字段 | 类型 | 描述 |
|---|---|---|
| `visual_blueprint` | json | Visual Blueprint IR v1.0（`fact_card == None`） |
| `safety_report` | json | 安全扫描报告 |

## CLI 用法

```bash
python -m app.plugins.functional.intent_blueprint.plugin --json '{
  "user_intent_text": "雷电将军 女仆装 黄昏",
  "task_mode": "general",
  "language": "zh"
}'
```

## 开发状态

- [x] Phase 1: 骨架（plugin.py + schemas.py + 测试骨架）
- [x] Phase 2: IR 副本 + core 拷贝
- [x] Phase 4: 核心逻辑实现（intent_core skill + blueprint_builder + rule_engine）

## 权威文档

- [node_io_contract.md](../node_io_contract.md) §2 — 本节点 IO 契约
- [visual_blueprint_ir_v1.md](../visual_blueprint_ir_v1.md) — IR 规格
- [visual_blueprint_system_plan.md](../visual_blueprint_system_plan.md) §6 — 节点职责
