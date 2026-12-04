---
name: lport-resource-ops
description: L-Port 本地推理的显存/内存预算与生命周期管理：判断模型或模板能否在当前机器安全加载、预防 OOM、处理 ComfyUI 与 llama 共存，并给出释放或切云端的路径。用户问显存/内存够不够、GPU 谁在占、能否同时跑、OOM、模型缓存或要释放/停止本地服务时使用。
whenToUse: 显存/内存/GPU 余量、本地模板能否跑、OOM、ComfyUI 模型缓存、llama 共存、释放显存、停止本地服务、本地与云端容量取舍。
---

# L-Port 显存与内存资源管理

## 激活条件

| IF | THEN |
| --- | --- |
| 用户问显存/内存/GPU 够不够、能否跑某个模板、能开几个任务 | 按本技能做容量预算，只读取证 |
| 用户反馈 OOM、模型加载失败、GPU 被占满 | 先取证，再按释放顺序处理 |
| 用户要求释放显存、停止/重启 ComfyUI 或 llama | 按本技能判断副作用，再走专用审批工具 |
| 用户只是问队列卡住、任务失败、日志异常 | 走 `lport-incident-response`，本技能只在涉及 GPU 容量时补位 |
| 用户要选本地模型族或云端 Provider | 走 `lport-model-routing` |
| 用户要下载、删除模型文件 | 走 `lport-model-curation` |

## 取证

1. 调用 `mcp__lport-steward__host_system_status`，读取 GPU 空闲/总显存、GPU 占用进程、内存和两个本地服务状态。
2. 调用 `mcp__lport-steward__env_health` 与 `mcp__lport-steward__queue_status`，确认节点在线、队列是否已有执行中/排队任务。
3. 目标是一个已注册模板时，调用 `mcp__lport-steward__workflow_list` 取 `min_vram_mb`、`model_family`、`engine_scope`、`estimated_time_sec`；需要细节再调用 `mcp__lport-steward__workflow_inspect`。
4. 需要确认模型是否存在时调用 `mcp__lport-steward__model_files`。文件大小是磁盘占用，不等于运行时显存或内存占用。

## 预算规则

- 使用**当前空闲显存**，不要用总显存冒充可用显存。
- 保留桌面、驱动和其他进程余量：`max(1024 MB, 总显存的 10%)`。这是保守启发值，不是模型实测值。
- 模板的 `min_vram_mb` 是门槛，不是保证值。所需安全余量至少为 `min_vram_mb + reserve`。
- 模板没有 `min_vram_mb` 或值为 0 时，结论只能是“未知，不能保证”，不能承诺能跑。
- 队列已有执行中或排队任务时，本地新任务默认等待；本地 worker 是串行消费，不要建议并发抢 GPU。
- llama 正在运行时，它的显存已经反映在空闲值里；停止它会释放显存，但也会中断本地 LLM 服务，必须先说明这个代价。
- 系统内存偏低或明显换页时，不要承诺加载成功；尤其在 CPU offload、大 VAE、放大模型场景要更保守。

## 决策表

| IF | THEN |
| --- | --- |
| `free_mb >= min_vram_mb + reserve` 且队列空闲 | 可尝试本地执行；说明仍是估算，执行时监控 |
| 空闲只够 `min_vram_mb`，不够余量 | 判定“紧张”；先释放缓存、减 batch，或改云端 |
| `free_mb < min_vram_mb` | 判定“不够”；不要创建本地任务，给释放或云端路径 |
| 模板没有显存门槛 | 判定“未知”；先确认模板/模型实测数据，不猜 |
| 已发生 OOM | 保留日志证据；释放缓存/重启节点/停 llama/切云端按顺序选，不先怪模型 |
| 用户要开多个本地任务 | 默认拒绝并发建议；改为串行或云端批处理 |

## 释放顺序

1. 先确认队列没有正在跑的任务；有任务时默认等它结束，只有用户明确要求中断才传 `force=true`。
2. ComfyUI 模型缓存：调用 `mcp__lport-steward__host_service_control_request(service='comfyui', action='free_vram')`，只创建审批；批准后重新调用 `host_system_status` 核对。
3. llama 占用：只有用户接受“本地 LLM 会停”后，才创建 `service='llama', action='stop'` 审批。
4. 第三方程序：从 `system.gpu_processes` 取精确 PID、进程名和 `local_mb`，调用 `mcp__lport-steward__host_process_stop_request`；不按进程名模糊杀。
5. `restart` / `stop` ComfyUI 只用于缓存释放无效、节点异常或用户明确要求；不得用 shell 直接杀进程。

## 输出格式

- 结论：可以跑 / 紧张 / 不够 / 未知。
- 证据：GPU 空闲与总显存、模板门槛、队列状态、主要占用进程、内存状态。
- 下一步：最小副作用的释放动作，或改云端/减 batch/换模板。
- 写操作只说“审批已创建，等待确认”；批准前不要说显存已经释放或服务已经停止。

## 示例

```text
[Input]
12GB 显卡，当前空闲 7GB，模板 min_vram_mb=6GB，队列空；想本地跑。

[Output]
结论：紧张（可尝试，但余量不足）
证据：free 7GB / total 12GB；min 6GB；reserve=max(1024MB, 1.2GB)=1.2GB；安全阈值 7.2GB；queue idle
下一步：先 `free_vram` 或减 batch；不承诺“一定不 OOM”；释放动作走审批
```

## 反模式

| IF | THEN |
| --- | --- |
| 用总显存冒充当前可用显存 | 判不合格：只看 free |
| 用模型文件大小推断显存占用 | 判不合格：文件大小 ≠ 运行时占用 |
| 模板无 `min_vram_mb` 仍承诺能跑 | 判“未知，不能保证” |
| 队列运行中建议并发抢 GPU | 判不合格：本地 worker 串行 |
| 审批未批准就说显存已释放 | 判虚假完成 |

## 禁止

- 禁止用 shell 的 `kill`、`taskkill`、`rm` 或重启容器来处理显存和模型。
- 禁止把模型文件大小、磁盘剩余空间当成显存。
- 禁止在队列运行中默认强制中断；`force=true` 必须有用户明确指令。
- 禁止声称某个模板“一定不 OOM”或“已经释放显存”。

## 相邻技能

| 场景 | 技能 |
| --- | --- |
| 队列/日志/服务异常 | `lport-incident-response` |
| 本地模型族与云端 Provider 选择 | `lport-model-routing` |
| 模型搜索、下载、删除 | `lport-model-curation` |
| 工作流注册、诊断、重扫 | `lport-workflow-triage` |
