# Blueprint Critic（蓝图审查员）

LLM 驱动的 VisualBlueprintIR 逻辑审查节点。

## 管线位置

```
vision_blueprint → blueprint_sanitizer → blueprint_critic → translator
```

## 职责

对清洗后的 IR 执行四维语义审查与修正：

1. **空间/物理逻辑** — 左右互搏、重力矛盾、侧身正脸冲突
2. **解剖与穿搭常识** — 赤足 vs 鞋袜、非机甲场景义肢
3. **语境一致性与长尾幻觉** — 场景类型 vs 元素割裂
4. **审美词汇升维** — 干瘪词汇 → Flux/SDXL 高阶提示词

## 输入

| 端口 | 类型 | 说明 |
|------|------|------|
| `visual_blueprint` | json | 待审查的 IR |
| `llm_config_id` | enum | LLM 配置选择 |
| `language` | enum | 报告语言 |
| `enable_spatial_logic` | boolean | 空间逻辑审查开关 |
| `enable_anatomy_check` | boolean | 穿搭常识审查开关 |
| `enable_context_consistency` | boolean | 语境一致性审查开关 |
| `enable_vocab_elevation` | boolean | 词汇升维开关 |

## 输出

| 端口 | 类型 | 说明 |
|------|------|------|
| `visual_blueprint` | json | 修正后的 IR（schema 与输入一致） |
| `critic_report` | json | 审查报告 |

## CLI 单跑

```bash
python -m app.plugins.functional.blueprint_critic.plugin --json '{"visual_blueprint": {...}}'
```

## 与 Sanitizer 的分工

- **Sanitizer**：纯 Python 规则，词法分析（黑名单匹配），0 LLM 调用
- **Critic**：LLM 驱动，句法+逻辑分析（语义推理），需要 LLM 调用

Sanitizer 能处理的（黑色手提包、blur 污染词等已知模式）不需要 Critic 重复处理。
Critic 处理 Sanitizer 无法覆盖的：跨字段逻辑矛盾、长尾幻觉、词汇升维。
