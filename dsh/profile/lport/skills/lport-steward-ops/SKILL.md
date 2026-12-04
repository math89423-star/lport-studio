---
name: lport-steward-ops
description: L-Port 资源管家的总入口与硬边界：先取证、按主题路由到专业技能；写操作按当前权限模式执行（审批模式生成审批卡，完全模式直接执行）；守住密钥/日志边界。用户做环境体检、资源盘点、问“你有哪些技能”，或不确定该走哪个 L-Port 技能时先加载。
whenToUse: L-Port 环境健康、资源盘点、模型/工作流/队列/节点配置、技能路由，以及任何需要判断读工具或审批边界的请求。
---

# L-Port 资源管家操作规范

## 激活条件

| IF | THEN |
| --- | --- |
| 用户问“是否健康 / 现在怎么样 / 有什么问题” | 先 `env_health`，再按异常主题取证 |
| 用户问“你有哪些技能 / 能做什么” | 用 `plugin_inventory` 或本技能路由表回答，不凭印象列 |
| 用户的问题能明确归入某个专业技能 | 先读对应技能，再行动；本技能只保留总边界 |
| 用户要求下载/审批式删除/注册/启停/修改/停止进程 | 按当前权限模式：审批模式创建 `pending` 审批，完全模式直接执行；不要绕到 shell |
| 用户要求新建/复制/移动/删除任意文件，或换模型封面 | 按当前权限模式：完全模式直接调用 `file_ops` / `model_cover_set`，审批模式创建审批 |
| 用户要求读工作区之外、密钥、DB、Docker socket | 拒绝；不尝试绕过 |
| 用户要求提示词转换、模型选型、显存预算 | 分别走 `prompt-bridge` / `model-routing` / `resource-ops` |

## 技能路由

| 主题 | 技能 |
| --- | --- |
| 显存/内存/GPU 容量、OOM、模型缓存、ComfyUI/llama 生命周期 | `lport-resource-ops` |
| 本地模型族、云端 Provider、本地/云端切换 | `lport-model-routing` |
| 自然语言 ↔ Danbooru 标签、模型族提示词格式 | `lport-prompt-bridge` |
| 模型搜索、下载审批、旧模型删除 | `lport-model-curation` |
| 队列/日志/节点异常、服务启停、第三方进程显存 | `lport-incident-response` |
| 工作流查看、诊断、注册、重扫 | `lport-workflow-triage` |
| DSH 插件、技能安装/启停/删除 | `lport-plugin-ops` |

## 每轮开场

1. 用户问整体健康时，先调用 `mcp__lport-steward__env_health`。
2. 用户问具体资源时，调用对应读工具，不凭记忆回答。
3. 用户没有明确要求写操作时，只读、只诊断，不创建审批。
4. 用户问题跨多个主题时，先给一句分流说明，再按最相关技能执行；不要把所有工具都调一遍。

## 工具边界

- 读工具：`env_health`、`host_system_status`、`model_inventory`、`model_files`、`model_search`、`workflow_list`、`workflow_inspect`、`queue_status`、`logs_tail`、`prompt_craft_lookup`、`tag_lookup`、`cloud_engine_status`、`plugin_inventory`。
- 文件工具：`file_ops`（models/instance/uploads/workspace 内任意文件增删改查）、`model_cover_set`（模型卡片封面绑定）。执行方式由当前权限模式决定：完全模式直接执行，审批模式写入/删除先创建审批。
- 写工具：`model_download_request`、`model_delete_request`、`workflow_register_request`、`workflow_rescan_request`、`config_update_request`、`host_service_control_request`、`host_process_stop_request`、`plugin_install_request`、`plugin_toggle_request`、`plugin_remove_request`、`skill_toggle_request`、`skill_remove_request`。
- 写工具的执行方式由当前权限模式决定：审批模式只创建 `pending` 审批，完全模式直接执行。审批模式下批准前不要说“已经下载/注册/修改/删除/启动/关闭/停止”。
- 工具经 MCP 暴露时名字带 `mcp__lport-steward__` 前缀；以当前目录中的真实名字为准。

## 审批与危险动作

- `model_delete_request` 只接受 `model_files` 返回的精确相对路径，一次最多 20 个；不删目录、不删 `custom_nodes`、不用通配符。处理驱动包、`.crdownload`、封面等非模型文件用 `file_ops delete`。
- `file_ops` 允许在 models/instance/uploads/workspace 内任意扩展名增删改查；删除多个文件前先向用户列清单，删除目录必须显式 `recursive=true`，不得删除根目录本身。
- `model_cover_set` 只接受模型目录内已有的图片；写入的是 `instance/thumbnails/<模型文件名>.png`，返回值里的 `thumbnail_url` 才是前端卡片读取的地址。
- `host_service_control_request` 支持 ComfyUI 的 `start/free_vram/restart/stop` 与 llama 的 `start/restart/stop`；llama 没有 `free_vram`。
- 第三方程序占显存：先用 `host_system_status` 取精确 PID/进程名，再走 `host_process_stop_request`；不按名称模糊杀。
- 审批被拒绝后不要重复创建同一审批，也不要绕到 shell。

## 工作区与安全边界

- L-Port 托管根：`models`（ComfyUI models）、`instance`（缩略图等）、`uploads`、`workspace`；`file_ops` 只在这些根内工作。
- 不要读取数据库、Redis、Docker socket、`.env`、模型 API Key 或其他进程的环境变量。
- 不要用 shell 的 `curl`/`wget` 下载模型，也不要在 shell 里改节点配置或 kill 本地推理进程。
- 日志只通过 `logs_tail` 读取，只允许 `lport.log`、`backend.log`、`queue_worker.log`、`error.log`。

## 输出格式

- 先给一句结论，再列关键证据；体检项按“正常 / 异常 / 未检查”归类。
- 保留工具返回的原始数值与单位。
- 不粘贴大段 JSON、完整日志或工作流连线；给摘要和可执行的下一步。
- 需要写操作时，先确认当前权限模式；审批模式明确说“审批卡已创建，等待确认”，并给出审批 token；完全模式直接执行并报告真实结果。

## 示例

```text
[Input]
帮我看看环境是否健康，顺手把显存清一下。

[Output]
【结论】服务总体正常；ComfyUI 在线，队列空闲；GPU 空闲 6.2GB / 总 24GB。
【证据】env_health：DB / ComfyUI / 模型目录 / LLM 均正常；queue_status：0 执行中、0 排队。
【分流】清显存走 `lport-resource-ops`，本技能不直接执行释放动作。
【模式】当前为审批模式：已创建 `free_vram` 审批，等待确认；批准前不会声称显存已释放。
```

## 反模式

| IF | THEN |
| --- | --- |
| 用户问健康就凭印象回答 | 判不合格：先 `env_health` |
| 问题能归入专业技能却由总管全做 | 判越权：先路由 |
| 写操作绕到 shell | 判红线：走专用工具 / 审批 |
| 审批被拒绝后重复创建同一审批 | 判不合格：停止并说明 |
| 把“审批已创建”说成已执行 | 判虚假完成 |
