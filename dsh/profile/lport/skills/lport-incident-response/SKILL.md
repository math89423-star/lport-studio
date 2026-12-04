---
name: lport-incident-response
description: L-Port 队列、日志与节点异常的诊断；先取证再动手，ComfyUI / llama.cpp 的显存与生命周期动作只能走专用审批工具。用户反馈任务卡住、执行失败、服务异常、队列堆积或要求排查最近日志时使用。
whenToUse: 任务卡住/失败、队列堆积、ComfyUI/llama 服务异常、日志诊断、启动/关闭/重启本地服务、释放 ComfyUI 缓存、第三方进程释放显存。
---

# L-Port 异常诊断

## 激活条件

| IF | THEN |
| --- | --- |
| 任务卡住、失败、队列堆积、服务不可达 | 按本技能取证并给恢复动作 |
| 用户要求启动/释放显存/关闭/重启 ComfyUI 或 llama | 先取证，再走 `host_service_control_request` 审批 |
| 用户要求停止占用显存的第三方程序 | 先取 PID/进程名，再走 `host_process_stop_request` 审批 |
| 用户问的是“显存够不够 / 能不能跑 / 能开几个” | 走 `lport-resource-ops` 做容量预算 |
| 用户问云端 Provider 失败或选型 | 走 `lport-model-routing` |
| 用户问提示词转换/格式 | 走 `lport-prompt-bridge` |

## 取证顺序

1. 先调用 `mcp__lport-steward__env_health`，确认数据库、ComfyUI、模型目录、LLM 和队列的总体状态。
2. 再调用 `mcp__lport-steward__queue_status`，记录排队、执行中、累计失败和最近失败任务。
3. 需要细节时调用 `mcp__lport-steward__logs_tail`，`name` 只能是 `lport.log`、`backend.log`、`queue_worker.log`、`error.log`，`lines` 不超过 200。
4. 根据证据判断是节点不可达、模型缺失、参数错误、队列阻塞还是配置问题；不确定时明确说“证据不足”。

## 输出格式

- 结论：当前是否影响新任务、影响范围。
- 证据：关键检查项、队列数字、日志中的错误摘要。
- 建议：先给不改配置的恢复动作；需要改节点配置时，说明应使用 `config_update_request` 创建审批。
- 不要粘贴完整日志，只摘与故障相关的几行。

## 示例

```text
[Input]
任务卡住：队列 3 个排队、1 个执行中 40 分钟。

[Output]
结论：影响新任务；执行中任务可能卡住
证据：env_health 正常；queue_status 3 排队 / 1 执行中 / 最近失败 1；error.log 摘要为节点超时（不含密钥）
建议：先查节点与队列；确认要重启再走 `host_service_control_request` 审批；不直接 shell kill
```

## 反模式

| IF | THEN |
| --- | --- |
| 审批已创建就说服务已重启/已释放 | 判虚假完成 |
| 日志里的密钥/token/cookie 原样展示 | 判泄露 |
| 按进程名模糊杀进程 | 判不合格：必须精确 PID |
| 用 shell kill / 重启容器绕过工具 | 判红线 |
| 证据不足仍硬下结论 | 判猜测：明确说“证据不足” |

## 本地服务动作

用户明确要求启动、释放显存、关闭或重启 ComfyUI / llama.cpp 时：

1. 先调用 `mcp__lport-steward__env_health` / `queue_status` 取证；需要看宿主整体占用时调用 `mcp__lport-steward__host_system_status`，确认 GPU 余量、服务是否在线、哪个进程在占显存。
2. 调用 `mcp__lport-steward__host_service_control_request`：
   - `service=comfyui`：`start` 拉起已离线节点；`free_vram` 卸载模型缓存并清理显存，节点保持在线；`restart` 重启进程；`stop` 关闭进程。
   - `service=llama`：只支持 `start` / `stop` / `restart`；llama.cpp 没有 `free_vram`，要释放显存只能 `stop`，并明确它会中断本地 LLM。
   - 两者启停都由宿主 node daemon 执行；daemon 不可用时会明确失败。
   - llama 默认端口 8081，避开 L-Port 前端 8080；显存不足时启动会 OOM，不要把“审批已创建”说成“已经启动”。
3. 明确告诉用户「已生成审批卡，等待你确认」；批准前不要声称动作已经执行。
4. 只有用户明确要求中断 ComfyUI 正在跑的任务时才传 `force=true`；默认先等队列清空。
5. 释放动作批准后，重新调用 `host_system_status` 核对显存；不要凭审批结果推断。

## 系统进程显存

用户要求释放“别的程序”占用的显存、且目标不是 ComfyUI / llama.cpp 时：

1. 先调用 `mcp__lport-steward__host_system_status`，从 `system.gpu_processes` 取 PID、进程名和 GPU 本地内存（`local_mb`，驱动计数器近似值）。
2. 调用 `mcp__lport-steward__host_process_stop_request(pid, name, reason)` 创建审批。只传精确 PID 和快照里的进程名，不做进程名模糊匹配、不批量杀进程。
3. System、dwm、explorer、vmmemWSL、Memory Compression、services、lsass、svchost 等系统关键进程受保护；不要尝试绕过保护名单。
4. ComfyUI / llama.cpp 自身仍用 `host_service_control_request`，不要用进程停止去关这两个服务。

## 禁止

- 禁止在 shell 里重启 L-Port 容器、直接 kill 进程、删除任务、清空队列、改数据库或改 `.env`；ComfyUI / llama.cpp 动作只能走 `host_service_control_request`，第三方程序只能走 `host_process_stop_request` 的精确 PID 审批。模型文件批量清理走 `model_delete_request`；用户明确授权的任意文件操作走 `file_ops`，不要用 shell `rm`。
- 禁止把日志里的密钥、token、cookie、内网地址原样展示。
- 没有用户明确要求时，不要创建配置修改或服务动作审批。
