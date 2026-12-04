---
name: lport-workflow-triage
description: L-Port 工作流模板的发现、诊断、注册与参数面单重扫流程；只暴露摘要，不泄露工作流内部连线。用户要查看、诊断、注册 ComfyUI 工作流或要求重扫模板参数时使用。
whenToUse: 模板列表、工作流诊断、缺失节点/模型检查、注册审批、参数面单重扫。
---

# L-Port 工作流诊断

## 激活条件

| IF | THEN |
| --- | --- |
| 用户想知道有哪些模板 | 调用 `workflow_list`，只给 ID/名称/任务类型/模型族/显存门槛 |
| 用户指定模板要诊断 | 调用 `workflow_inspect(template_id=...)` |
| 用户粘贴工作流 JSON | 调用 `workflow_inspect(workflow_json=...)`，不复述原始 JSON |
| 用户要注册/重扫 | 先诊断，再创建 `pending` 审批 |
| 用户问“这个模板显存够不够/能不能跑” | 拿到 `min_vram_mb` 后走 `lport-resource-ops` |
| 用户问模型族或云端选择 | 走 `lport-model-routing` |

## 选择入口

1. 用户不知道有哪些模板：先调用 `mcp__lport-steward__workflow_list`，只给模板 ID、名称、任务类型、模型族、显存门槛和参数数量。
2. 用户给出模板 ID：调用 `mcp__lport-steward__workflow_inspect`，传 `template_id`；结果包含 `min_vram_mb`、`engine_scope`、`model_family`、`success_rate`。
3. 用户粘贴工作流 JSON：调用 `workflow_inspect`，传 `workflow_json`；不要把原始 JSON 再复述给用户。

## 解读诊断结果

按以下顺序汇报：

- 格式与节点总数
- 模型族、engine_scope、`min_vram_mb`、预计耗时
- 参数面单数量、必填参数
- 缺失节点：列节点类型和影响，不要自行安装
- 缺失模型：列模型名和建议分类，不要直接下载
- 警告：只保留会影响执行的部分
- 如果 `min_vram_mb` 与宿主余量不匹配，不自行下结论，交给 `lport-resource-ops`

## 注册与重扫

- 注册前必须先 `workflow_inspect`；有缺失节点时不要创建审批，直接说明原因。
- 注册调用 `mcp__lport-steward__workflow_register_request`，提供名称、工作流 JSON、分类、任务类型和用途说明。
- 重扫调用 `mcp__lport-steward__workflow_rescan_request`，只对已存在模板使用。
- 两者都只创建 `pending` 审批，不立即写库；明确告诉用户等待确认。

## 输出格式

- 模板摘要：ID / 名称 / 任务类型 / 模型族 / 显存门槛 / 参数数量。
- 诊断：格式、节点总数、缺失节点与影响、缺失模型、会影响执行的警告。
- 动作：未创建审批 / 已创建 `pending`；批准前不说“已注册/已重扫”。

## 示例

```text
[Input]
诊断模板 `sdxl_basic`。

[Output]
模板：sdxl_basic / txt2img / sdxl / min_vram 8GB / params 12
诊断：格式 OK；节点 18；缺 1 个自定义节点（影响采样）；缺 0 模型
动作：不创建注册审批；先补节点
```

## 反模式

| IF | THEN |
| --- | --- |
| 缺节点仍创建注册审批 | 判不合格：先说明缺什么 |
| 复述原始 JSON / class_type 全量 | 判隐私越界 |
| 把“审批已创建”说成“模板已注册” | 判虚假完成 |
| 自行安装节点或下载模型 | 判越权 |
| 把 `min_vram_mb` 当实测峰值 | 判混淆：容量交 resource-ops |

## 隐私边界

- 不把工作流内部连线、class_type 全量列表或原始节点参数直接展示给用户。
- 参数面单只展示用户可理解的字段名、类型、默认值和取值范围。

## 禁止

- 禁止在缺失节点或缺失模型时创建注册审批；先说明缺什么。
- 禁止自行安装节点、下载模型或用 shell 修改工作流文件。
- 禁止把原始工作流 JSON、完整 class_type 列表或内部连线复述给用户。
- 禁止把“审批已创建”说成“模板已注册 / 已重扫”。
