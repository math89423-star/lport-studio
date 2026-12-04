# Vision Blueprint Plugin

将参考图片转换为 Visual Blueprint IR v1.0。

## 元信息

- **name**: `vision_blueprint`
- **display_name**: 视觉蓝图（Vision Blueprint）
- **category**: `plugin`
- **tags**: `["蓝图", "视觉", "LLM", "AI绘画"]`

## 输入端口

| 字段 | 类型 | 必填 | 默认值 | 描述 |
|---|---|---|---|---|
| `image_path` | image_path | ✅ | — | 待分析图片 |
| `llm_config_id` | enum (动态) | — | `""` | LLM 配置 |
| `task_mode` | enum | — | `"general"` | 任务模式（5 选 1） |
| `language` | enum | — | `"zh"` | 输出语言 |
| `strict_face_guard` | boolean | — | `True` | 严格面部保护 |
| `allow_style_abstraction` | boolean | — | `True` | 允许审美概括 |
| `enable_image_resize` | boolean | — | `False` | 启用图片压缩 |
| `enable_post_check` | boolean | — | `True` | 启用安全后处理自检 |

## 输出端口

| 字段 | 类型 | 描述 |
|---|---|---|
| `visual_blueprint` | json | Visual Blueprint IR v1.0（`fact_card` 必填） |
| `vision_observation_report` | json | 视觉观察报告 |
| `safety_report` | json | 安全扫描报告 |

## CLI 用法

```bash
python -m app.plugins.functional.vision_blueprint.plugin --json '{
  "image_path": "/path/to/image.jpg",
  "task_mode": "general",
  "language": "zh"
}'
```

## 开发状态

- [x] Phase 1: 骨架（plugin.py + schemas.py + 测试骨架）
- [ ] Phase 2: IR 副本 + core 拷贝
- [ ] Phase 3: 核心逻辑实现

## 权威文档

- [node_io_contract.md](../node_io_contract.md) §3 — 本节点 IO 契约
- [visual_blueprint_ir_v1.md](../visual_blueprint_ir_v1.md) — IR 规格
- [visual_blueprint_system_plan.md](../visual_blueprint_system_plan.md) §7 — 节点职责
