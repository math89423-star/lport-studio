# ARCHITECTURE.md — L-Port Studio 代码地图

> 本文件是**架构唯一信源**：路径、端口、分层、数据表、链路均以当前代码为准。
> 改模块/表/端点/职责时，同一提交内更新本文件；与代码不一致视为缺陷。
> 历史架构文档（旧 `docs/ARCHITECTURE.md`）已废弃删除；项目记忆见 `memory/README.md`，接手规则见 `AGENTS.md`。

## 0. 一句话

AIGC 创作领域的垂直低代码编排平台：把生图/生视频链路中的工具抽象为节点，拖拽编排；ComfyUI 是第一个复杂外设，云端 Provider 是第二类执行面。

**编排层不关心节点内部是什么，只关心端口契约。**

## 1. 运行时拓扑

```
浏览器
  │  http://localhost:8080
  ▼
[lport_frontend]  Nginx :80 ── SPA(/) + /api 反代(backend:5000) + WebSocket upgrade
  │
  ├──► [lport_backend]  Gunicorn :5000（4 worker × 4 thread，--preload，timeout 600s）
  │        ├──► [lport-mysql]  mysql:8.4  库 lport（compose 内网，无宿主端口）
  │        ├──► [lport-redis]  redis:8-alpine  GPU 探针缓存（compose 内网，无宿主端口）
  │        ├──► [lport_som]    MobileSAM HTTP :8001（GPU 可选）
  │        ├──► 外部 ComfyUI   http://YOUR_COMFYUI_HOST:8188（GPU 机器）
  │        ├──► 云端 Provider  GPT-Image / Flux / NovelAI / Tsubaki（经宿主代理出网）
  │        └──► [searxng]      公共 infra（web_search 走它；DDG 直连为回退）
  │
  └──► [lport_cloudflared]  tunnel → frontend:80（公网入口，隐藏宿主 IP）
```

| 服务 | 容器 | 端口 | 说明 |
|---|---|---|---|
| 前端 | `lport_frontend` | `8080→80`（`FRONTEND_PORT`） | 多阶段构建；Nginx 反代 `/api/`，`client_max_body_size 50M` |
| 后端 | `lport_backend` | 容器内 `5000` | Flask 3 + Gunicorn；健康检查 `/api/health`；只入队，不执行任务 |
| 队列 worker | `lport_queue_worker` | — | 与 backend 同镜像；`python -m src.queue_worker`；唯一串行消费者 |
| 分割 | `lport_som` | 容器内 `8001` | MobileSAM；输出写回 `data/outputs`（同卷 rw） |
| 数据库 | `lport-mysql` | 容器内 `3306` | 项目自有实例，独立卷 `lport-mysql-data`；不发布宿主端口 |
| 缓存 | `lport-redis` | 容器内 `6379` | GPU 探针状态共享缓存；不参与任务队列，不发布宿主端口 |
| 隧道 | `lport_cloudflared` | — | `tunnel --url http://frontend:80` |
| 前端 dev | 宿主进程 | `5174` | vite；`/api` 经前端容器 Nginx 反代，不直连 backend |

数据落点（bind 挂载，`down` 不丢）：

| 宿主路径 | 容器路径 | 内容 |
|---|---|---|
| `app/backend/data/outputs` | `/app/data/outputs` | 生成结果、SoM 拼图、copilot 上传图 |
| `app/backend/data/uploads` | `/app/data/uploads` | 用户上传、封面/缩略图源 |
| `app/backend/data/libraries` | `/app/data/libraries` | 素材库（投流/方案包依赖） |
| `app/backend/data/blueprint_shards` | `/app/data/blueprint_shards` | intent_blueprint 分片缓存与运行留档 |
| `app/plugins` | `/app/plugins` (ro) | 插件代码只读挂载 |
| `${HOME}/.lport` | `/root/.lport` (ro) | 本地创作指令段（不进仓库） |

## 2. 启动链

### 2.1 后端 `app/backend/run.py → src/__init__.py:create_app()`

| # | 动作 | 代码 |
|---|---|---|
| 1 | 读 `app/backend/.env`；Windows 下 stdout 切 UTF-8 | `run.py:18-27` |
| 2 | `Config` 计算 `DEPLOYMENT_MODE` / DB URI / 路径 | `src/core/config.py:8-94` |
| 3 | `HF_HUB_OFFLINE=1` 默认；清理 `no_proxy` 裸中括号（防 httpx 崩） | `src/__init__.py:32-43` |
| 4 | OpenTelemetry 初始化（Flask/Requests instrument；SQL 追踪默认关） | `src/__init__.py:52-77` |
| 5 | `db.init_app` → 创建 `PersistentTaskQueue`（API 只入队；worker 进程消费） | `src/__init__.py:80-84` |
| 6 | 注册全局错误处理 + 请求日志中间件 | `src/__init__.py:87-91` |
| 7 | `register_blueprints(app)`（39 蓝图 / 40 次注册） | `src/api/__init__.py:46-103` |
| 8 | 插件系统：`PluginLoader` 从 `app/plugins` 加载静态插件 | `src/__init__.py:97,180-201` |
| 9 | `db.create_all()`（重复索引/并发 DDL 降级为警告） | `src/__init__.py:126-133` |
| 10 | `recover_crash_state()` 清理幽灵任务（API 跳过 task_logs，worker 回收） | `src/__init__.py:136` |
| 11 | 云端虚拟节点、动态参数单节点注入（模板与参数面单默认空白，不再播种） | `src/__init__.py:139-155` |
| 12 | `GPUWatchdog.start(app)` 异构引擎雷达（仅 API 角色） | `src/__init__.py:158` |
| 13 | `SuliAutowatch.start(app)` 导演包收件箱自动回执（仅 API 角色） | `src/__init__.py:163-166` |
| 14 | `atexit` 停队列/看门狗/自动回执 | `src/__init__.py:169-175` |

注意：`create_all()` 是建表入口，项目没有可用的 Alembic 链；schema 变更走 `app/backend/migrations/` 幂等脚本 + DB_SAFETY。

### 2.2 前端 `app/frontend/src/main.ts`

```
createApp(App)
 → pinia → naive-ui → router
 → setupGlobalErrorHandler() + 全局组件(ErrorDialog/SkeletonFlow/CommandPalette)
 → themeStore.init() → appStore.initSystemMode()（GET /api/system/mode）
 → mount('#app')
```

## 3. 仓库根目录

| 路径 | 是什么 | 受控 |
|---|---|---|
| `app/backend/` | Flask 后端（`src/` 为代码根） | ✅ |
| `app/frontend/` | Vue 3 前端 | ✅ |
| `app/plugins/` | 静态插件 + 动态参数单节点 | ✅ |
| `config/` | Compose、环境模板、前端 env、ComfyUI 启动参数 | ✅ |
| `custom_nodes/ComfyUI-L-Port-Connector/` | 注入 ComfyUI 的加载器/桥接插件 | ✅ |
| `dsh/plugins/lport-gates/` | DSH harness 闸门 TS 插件（G1-G5） | ✅ |
| `memory/` | 项目记忆库（standards/pitfalls/plans/research/reports/domain/archive） | ✅ |
| `scripts/` | 仓库级运维脚本（素材去重/对齐/资源更新） | ✅ |
| `tests/` | promptfoo 用例与方案包（非 pytest） | ✅ |
| `third/` | 外部依赖源码：FreeVideo/anima_assets/external_adapters/sdxl_assets | 部分 |
| `app/backend/data/` | 运行数据（容器 bind） | ❌ 不进 git |
| `data/`（根） | 旧直跑时代遗留（`outputs`/`uploads`/`backend`），现行容器不用 | ❌ |
| `runs/` | 本地验收脚本与产物（不受控） | ❌ |

## 4. 后端分层

```
api/            薄路由：parse → service → ok()/fail()；≤8 行；不碰 ORM
application/    用例编排：task_executor_service / task_execution_context / task_preparation
domain/         纯领域：cluster（GPU 路由/健康）、execution（Capability/Quote/Job/Receipt 契约）、plugin（插件模型）
services/       业务服务：workflow / execution / ai / media / cluster / system_setting / suli_autowatch
models/         SQLAlchemy 模型（24 张表，含 Steward 3 张审批/审计/作业表）
schemas/        Pydantic / 请求响应结构
infrastructure/ adapters(engine) / plugin_loader / dynamic_plugin_loader / deployment / http / observability
core/           config / extensions / serial_executor / celery_app(工厂兼容) / init_templates
skills/         运行时 Agent 技能（模型族基座 + 意图/参数）
utils/          logger / crash_recovery / task_state_machine / 通用工具
```

### 4.1 分层契约（架构铁律）

1. **依赖方向单向**：`api → services/application → domain/infrastructure`。`services/` 禁止 import `src.api`。
2. **API 薄路由**：只 parse → delegate → return；ORM 只在 Service。响应统一 `ok()/fail()`。
3. **参数单是 Agent 唯一可见面**：Agent 不接触 `class_type`/workflow JSON；参数单按 `engine_type` 分派。
4. **插件双运行面等价**：CLI 与节点图执行 byte-equal；5 条契约见 `app/plugins/README.md`。
5. **单一信源**：HTTP 层 `utils/request.ts`；主题 `themeStore`；参数控件 `shared/param-sources/registry`；Prompt `.md`；插件仓储 `plugin_loader`。
6. **执行器持久队列 + 单 worker 串行**：`create_task_queue()` 返回 `PersistentTaskQueue`。API 只把任务标记为 `queued`；独立 `queue-worker` 从 `task_logs` 领取并串行执行。不要引入 Celery/分布式 worker/多消费线程；并发扩展需架构师裁定。
7. **服务端不使用 Celery/RabbitMQ/Redis 做任务队列**；Compose 中 `celery-worker` 已摘除，替换为同镜像的 `queue-worker`。
8. **部署模式抽象保留但不改变运行事实**：`infrastructure/deployment/` 有 desktop/server 上下文，队列类型字段仍写 celery，实际工厂不消费——不要据此以为 server 会走分布式队列。

## 5. API 蓝图地图（39 蓝图 / 40 注册）

### 5.1 业务核心（`api/core/`）

| 前缀 | 蓝图/文件 | 管什么 |
|---|---|---|
| `/api/generate` | `task_generation/` | 生成任务创建、状态、取消 |
| `/api/templates` ×6 | `templates/{common,crud,cloud,scan,params,assets}.py` | 模板大盘/CRUD/云端/扫描/参数/资产绑定 |
| `/api/library` | `task_history/` | 时光画廊、历史任务与产物 |
| `/api/copilot` | `copilot_routes.py` | 对话、SSE `/chat/stream`、会话/附件/提议 |
| `/api/presets` | `presets.py` | 工作流预设 CRUD |
| `/api/param-schemas` | `param_schemas.py` | 参数面单 CRUD/校验 |
| `/api/tasks` | `tasks_routes.py` | 任务查询/重试/产物 |
| `/api/workflows` | `workflows_routes.py` | 工作流实例/草稿/编译 |
| `/api/gpu-nodes` | `system/gpu_nodes.py` | GPU 节点注册/心跳/能力 |
| `/api/pipeline` | `pipeline_routes.py` | 管线画布 CRUD/运行/节点元数据 |
| `/api/mask` | `mask_routes.py` | 遮罩生成/编辑 |
| `/api/workflow-runs` | `workflow_runs.py` | 运行记录、节点事件、断点/恢复 |
| `/api` → `/anima/*` | `anima_assets.py`、`character_resolution_api.py` | Anima 词库索引、角色解析预览/决策 |
| `/api/reviews/static` | `static_review_routes.py` | Phase A 静态审查会话/Proposal |
| `/api/touliu` | `touliu_routes.py` | 素材文件直出、素材库扫描支撑（独立投流页已移除） |
| `/api/execution` | `execution/` | Atelier 执行契约：能力目录、报价、JobSpec、回执 |
| `/api/steward` | `steward.py` | 资源管家：SSE 对话、工具目录、环境/模型/工作流/队列只读工具、审批式写操作、下载作业与审计 |

### 5.2 系统与资产（`api/system/`）

| 前缀 | 文件 | 管什么 |
|---|---|---|
| `/api/assets` | `assets.py` | 物理资源扫描/列表/缩略图 |
| `/api/assets/metadata` | `asset_metadata.py` | 资产元数据/兼容性 |
| `/api/telemetry` | `telemetry.py` | 前端遥测 |
| `/api/probes` | `probes.py` | 轻量探针 |
| `/api/system/gpus` | `gpus.py` | GPU 配置 |
| `/api/system` | `directory_selector.py` | 目录选择器（可选加载） |
| `/api` | `health.py` | `/api/health`、`/health/ready`、`/health/live` |
| `/api/system/logs` | `logs.py` | 运行日志查询 |
| 兼容旧前缀 | `assets/telemetry/probes` 二次注册 | `/api/system/*` 别名 |

### 5.3 设置（`api/settings/`）

`/api/settings/gpu`、`/api/settings/llm`、`/api/settings/vlm`、`/api/settings/cloud-engine`、`/api/settings/search`、`/api/settings/resources`。

另有轻量路由 `GET /api/system/mode`（零 DB 依赖，返回 `app_mode`）。

## 6. 数据层（MySQL `lport`，24 张表）

| 域 | 表 | 模型文件 |
|---|---|---|
| 模板/参数 | `workflow_templates`、`param_schemas`、`workflow_presets` | `workflow_template.py`、`param_schema.py`、`workflow_preset.py` |
| 会话/Agent | `copilot_sessions`、`copilot_messages`、`session_attachments`、`structured_intent_records`、`conversation_memory_records`、`asset_metadata_records` | `chat_model.py`、`copilot_models.py`、`conversation_memory_model.py` |
| 执行 | `workflow_runs`、`node_runs`、`execution_events`、`breakpoints` | `execution_models.py` |
| 执行契约 | `execution_jobs`、`execution_slots`、`execution_receipts` | `execution_job.py` |
| 任务 | `task_logs` | `task_log.py` |
| 资源管家 | `steward_approvals`、`steward_audit`、`steward_jobs` | `steward.py` |
| 配置 | `llm_config`、`gpu_configs`、`cloud_engine_configs`、`system_settings` | `config_model.py`、`cloud_engine_config_model.py`、`system_setting.py` |

- 建表：`create_all()`；迁移脚本：`app/backend/migrations/`（幂等，先备份）。
- 当前运行库实际 24 张表；`models/static_review.py` 的三张审查表未进入 `create_all()`，使用静态审查 API 前需先补建/迁移。
- `models/agent_contracts.py` 是 Agent 响应的 Pydantic 契约（非表），不要当 ORM 模型登记。
- 数据库真源：容器 `lport-mysql` 的 `lport` 库；宿主不发布端口。
- 旧 SQLite `app/backend/instance/lport_desktop.db` 已删除；`desktop` 分支仍在代码里，但**不作为现行部署形态**。

## 7. 执行引擎

```
POST /api/generate
  → TaskPreparation（模板/参数单/资产校验）
  → PersistentTaskQueue.submit(task_id)  （只标记 queued，请求立即返回）
  → [queue-worker] claim → 状态机 queued → running
      → engine=cloud → CloudRunner → CloudAdapter → provider(gpt_image/flux/novelai/tsubaki)
      → 有 template_id → CompiledTaskRunner
            → WorkflowAnalyzer 编译 → 上传资产到 ComfyUI → TaskExecutor.execute_with_failover
            → ComfyUIAdapter → 本地 GPU :8188
      → 无模板 → TaskDispatcher.dispatch_and_execute（遗留）
      → 无可用节点 → 明错失败（不排队）
  → 状态机 TaskStateMachine + TaskLog/WorkflowRun 落库
  → ImageService 保存产物 → 异步打标/聚类
```

| 组件 | 文件 | 职责 |
|---|---|---|
| `PersistentTaskQueue` | `core/persistent_task_queue.py` | 数据库持久队列；API 入队，worker 单条领取并串行执行 |
| `queue_worker` | `src/queue_worker.py` | 独立 worker 入口；`create_app(role='queue_worker')` + `run_forever` |
| `SerialExecutor` | `core/serial_executor.py` | 兼容别名，指向 `PersistentTaskQueue` |
| `CompiledTaskRunner` | `services/execution/runners/compiled_runner.py` | 编译工作流、上传资产、带故障迁移执行、存结果、打标 |
| `CloudRunner` | `services/execution/runners/cloud_runner.py` | 云端引擎任务 |
| `TaskExecutor` | `application/task/task_executor_service.py` | ComfyUI 执行/失败迁移 |
| `AdapterFactory` | `infrastructure/adapters/engine/__init__.py` | 按 engine_type 选适配器 |
| `ComfyUIAdapter` / `CloudAdapter` | `infrastructure/adapters/engine/` | 两个执行面 |
| Provider | `engine/providers/{gpt_image,flux,novelai,tsubaki}_provider.py` | 云端协议差异 |
| `GPURouter` / `GPUWatchdog` | `domain/cluster/services/gpu_router.py`、`services/cluster/health_watchdog.py` | 节点选择/心跳 |
| `TaskStateMachine` | `utils/task_state_machine.py` | 任务状态迁移合法性 |

执行引擎三定律：① 节点串行；② 多输入等齐才触发；③ 上游异常 → 下游 SKIPPED（不部分执行）。

### 7.1 执行契约（已接入 HTTP / 队列 / ORM）

`domain/execution/` 定义 Atelier → L-Port 的执行面协议，不承载创作语义：

- `contracts.py`：`Capability` / `QuoteRequest` / `ExecutionPlan` / `Quote` / `JobSpec` / `Receipt`；字段校验与稳定参数哈希。
- `quote_engine.py`：确定性报价；按 `stage` + `policy` + budget/deadline + 风格标签打分；不发网络请求、不读 DB、不调 LLM。
- `services/execution/`：`CapabilityCatalogService` 把活跃 GPU / 云端 Provider 投影成能力目录；`ExecutionQuoteService` 接报价；`ExecutionJobService` 把 `JobSpec` 落 `execution_jobs` + `task_logs` 并入 `PersistentTaskQueue`；`ExecutionReceiptService` 在 completed/failed/cancelled 写入 `execution_receipts`。
- HTTP：`GET /api/execution/capabilities`、`POST /api/execution/quote`、`POST /api/execution/jobs`、`GET /api/execution/jobs`、`GET /api/execution/jobs/<job_id>`、`GET /api/execution/receipts/<job_id>`。配置 `LPORT_EXECUTION_API_KEY` 后要求 `X-LPort-Execution-Key` 或 Bearer；`LPORT_EXECUTION_PROJECT_ID` 用于单租户项目隔离。
- 失败/取消不再硬删 `TaskLog`；终态回执独立持久化，`GET /api/execution/jobs/<job_id>` 可同时看到 job、task 与 receipt。

## 8. 插件系统

### 8.1 两类插件

| 类型 | 来源 | 注册方式 | 例子 |
|---|---|---|---|
| 静态插件 | `app/plugins/{builtin_io,functional,external}/` | `PluginLoader.load_plugins_from_directory()` → `PluginRepository` | 12 个 IO 插件、8 个功能插件、1 个外部插件 |
| 动态插件 | DB `param_schemas` | `refresh_all_param_schemas()` 把参数单注入仓储，成为节点 | 云端/模板参数单 |

### 8.2 目录

```
app/plugins/
├── base.py / README.md          # PluginBase + 5 条硬契约
├── builtin_io/                  # boolean file image_input image_output json_input json_output
│                                # mask_input mask_output number slider text_input text_output（12）
├── functional/
│   ├── visual_blueprint_system/ # ~18 节点：intent/vision/tag_review/assemble + 9 族转写器
│   │                            # + character_sheet/comic_page_diverge/anima_family/asset_resolver
│   ├── story_text/              # 故事文本链（含 suli 技能副本）
│   ├── prompt_vision/ seg_prompt/ video_prompt/ h3_prompt/
│   ├── pipeline_static_reviewer/
└── external/
    └── danbooru_search_online/  # 在线标签检索
```

### 8.3 五条硬契约（详见 `app/plugins/README.md`）

1. 继承 `PluginBase`，实现 `execute(params, context)`。
2. 双运行面等价：`python -m ...plugin --json` 与节点执行输出一致。
3. 不直接碰全局状态/DB；依赖经 context 注入。
4. 输入输出可 JSON 序列化，错误结构化返回。
5. 新插件必须在仓储可发现（目录 + `plugin.py` 入口），并补 CLI/节点两侧测试。

## 9. Agent 子系统（`services/ai/`）

### 9.1 对话链

```
POST /api/copilot/chat[/stream]
  → ChatService.chat()
      ① 会话创建/恢复（CopilotSession + 最近 20 条历史）
      ② Layer 1/2/3 上下文装配（ContextAssembler，稳定内容在前、易变在后）
      ③ 前置门 _run_pre_gates：
           Gate 1 参数列举短路（0-LLM）
           Gate 2 槽位门（S1；缺槽位直接反问）
      ④ 联网门 _apply_web_search_gate（本地 8B 强制摘除 web_search）
      ⑤ EngineRouter.select(intent, gpu_status) → comfyui_local / cloud
      ⑥ LLMService.chat_with_tools（Full 轨并行工具；Lite 轨串行）
      ⑦ 后置校验 _run_post_verify（emoji 剥离 + 来源声明校验）
  → SSE 逐块返回；提议（::proposal）由前端确认后应用
```

| 组件 | 文件 |
|---|---|
| 主编排 / SSE | `copilot/chat_service.py`、`api/core/copilot_routes.py` |
| 门链 | `copilot/gates.py`（Gate1/2、联网门、后置校验） |
| 意图检测/槽位 | `copilot/slot_gate.py` |
| 上下文装配/token 估算 | `copilot/context_assembler.py` |
| Prompt 加载/占位符白名单 | `copilot/prompt_loader.py` |
| 引擎路由 | `copilot/engine_router.py` |
| LLM 调用/工具多轮 | `services/ai/llm_service.py` |
| 模型上下文窗口 | `services/ai/model_context_map.py` |
| 供应商目录/实时拉模型 | `services/ai/llm_provider_catalog.py`、`api/settings/settings_llm.py` |

### 9.2 工具集与 Prompt

| 项 | 现状 |
|---|---|
| 工具注册 | `services/ai/tools/__init__.py`：`PIPELINE_CHAT_TOOLS` 31、`CREATIVE_CHAT_TOOLS` 31、`QUERY_CHAT_TOOLS` 12 |
| 工具契约 | `strict=True` + `additionalProperties:false`；返回 `{query,candidates,found,source}`；异常不炸链 |
| System Prompt | `copilot/prompts/`：pipeline/creative/query × Full/Lite 六份 + `copilot_mutations_prompt.md` |
| 运行时技能 | `src/skills/`：`anima/cloud_nl/flux/novelai/sdxl/tsubaki` 六族基座 + `intent-expander` + `params` |
| 防编造 | `prompts/pipeline_chat_system.md` [防编造铁律]；工具优先、本地→联网级联 |
| 意图记录 | `structured_intent_records` 表 + `copilot_models.py` |

8B 档位：工具面收窄、`max_tool_rounds` 4-5、并行关闭、web_search 硬门；云端 Full 轨全量。裁定见 `memory/standards/CAPABILITY_TIER_RULING.md`。

### 9.3 Steward 资源管家工具与技能

| 项 | 现状 |
| --- | --- |
| 工具网关 | `services/steward/tool_registry.py`：25 个工具（13 读 / 12 写），经 MCP stdio 桥暴露 |
| 资源只读 | 环境/宿主/模型/工作流/队列/日志/插件 + `prompt_craft_lookup` / `tag_lookup` / `cloud_engine_status` |
| 标签词库 | `glossary_tools` 运行时读取 `/third/sdxl_assets/glossary`；backend 只读挂载 `./third/sdxl_assets/glossary` |
| 运行时技能 | `dsh/profile/lport/skills/`：steward-ops、resource-ops、model-routing、prompt-bridge、model-curation、workflow-triage、incident-response、plugin-ops |
| 提示词 | `services/steward/prompts/`：persona/system/runtime/permissions 分文件；`prompt_loader.py` 负责注册表与占位符。人格走 DSH `personaPrefix`，工作区 `AGENTS.md` 只保留规程 |
| 审批写操作 | 模型下载/删除、工作流注册/重扫、节点配置、服务启停、宿主进程停止、插件/技能管理；只落 `steward_approvals(pending)` |
| 云端可执行面 | `gpt_image` / `flux` / `novelai`；`gemini` 未实现，`tsubaki` 占位，`seedream`/`nano_banana` 当前仅有提示词语法 |

## 10. 前端地图（`app/frontend/src/`）

### 10.1 技术栈与入口

Vue 3 + TypeScript + Vite 8 + Pinia + Vue Router + Naive UI + Tailwind 4 + DaisyUI + VueFlow + lucide-vue-next。包管理：本地 `pnpm`，镜像构建用 `npm ci`。

### 10.2 路由与 features

| 路由 | 组件 | feature | 用途 |
|---|---|---|---|
| `/` → `/templates` | `TemplatesView.vue` | `templates` | 模板大盘（默认首页） |
| `/deconstruct` → `/templates` | redirect | — | 拆解台页面已拆除，旧入口兼容 |
| `/workbench` | `WorkbenchView.vue` | `workbench` | 工作台总览 |
| `/pipeline` | `PipelineView.vue` | `pipeline` | VueFlow 多标签管线画布 |
| `/generate`、`/generate/:tab` → `/templates` | redirect | — | 生图页已并入模板快速试用 |
| `/prompt` → `/templates` | redirect | — | 提示词管线归 Atelier，旧入口兼容 |
| `/art-plan` → `/templates` | redirect | — | 单图执行侧已移交 Anime，旧入口兼容 |
| `/text/:pageKey` → `/templates` | redirect | — | 文本创作归 Atelier，旧入口兼容 |
| `/templates` | `TemplatesView.vue` | `templates` | 模板大盘 |
| `/scanner/params` | `ScannerParamsView.vue` | `scanner` | 模板参数封装 |
| `/scanner`、`/scanner/check` → `/scanner/params` | redirect | `scanner` | 旧环境检查入口兼容；ComfyUI 环境预检已移除 |
| `/cloud-builder` | `CloudBuilderView.vue` | `cloud-builder` | 云端参数单构建 |
| `/intent-designer/:intentId` → `/templates` | redirect | — | 创作意图归 Atelier，旧入口兼容 |
| `/parameter-sheet/:planId` → `/scanner/params` | redirect | `scanner` | 旧方案参数单入口兼容；执行面单模型保留 |
| `/creative` → `/templates` | redirect | — | 旧入口兼容 |
| `/assets` | `AssetsView.vue` | `assets` | 资源管理（本地模型/插件 + 云端 API/额度） |
| `/agent` | `AgentView.vue` | `agent` | 资源管家全屏页（chat-first，SSE 工具轨迹/产物卡/审批卡；输入框支持 @图片N 内联引用本轮图片） |
| `/resources` → `/assets` | redirect | `assets` | 资源管理旧入口兼容 |
| `/library` | `LibraryView.vue` | `library` | 时光画廊/素材库 |
| `/touliu` → `/assets` | redirect | — | 投流素材独立页已删除，旧书签兼容 |
| `/settings` | `SettingsView.vue` | `settings` | 系统设置 |

`features/shared` 为跨 feature 复用（copilot 组件、presets、param-sources）。

### 10.3 状态与数据层

| 层 | 文件/目录 | 职责 |
|---|---|---|
| Stores（11） | `stores/{appStore,computeStore,galleryStore,templateStore,themeStore,useIntentStore,usePlanStore,useSessionStore,useVlmStore,useWorkspaceStore,workflowStore}.ts` | 全局/页面状态 |
| HTTP | `utils/request.ts`（`API_BASE`、超时、错误处理、日志） | 唯一请求封装；SSE 用 `fetch`+`ReadableStream`（`useSessionStore.ts`、`promptTaskStore.ts`） |
| API 封装 | `core/api/{copilot,steward,plan,staticReviewApi,character-resolution,cloudResources}.ts` | 领域 API；Steward 用 fetch + ReadableStream 解析 SSE |
| 参数源 | `shared/param-sources/{registry,types,mask}.ts` + `MultiSourceParamControl.vue` | 参数控件统一注册表 |
| 主题 | `styles/{design-tokens,color-service}.css` + `themeStore` | 三层 token + 双主题 |
| 快捷键等 | `core/composables/{useIntentCache,useShortcuts,useToast}.ts` | 跨页能力 |
| 全局组件 | `components/global/{ErrorDialog,SkeletonFlow,CommandPalette}.vue` | 错误/骨架/命令面板 |

### 10.4 管线编辑器

`features/pipeline/`：27 个 `.vue`（画布/节点卡片/侧栏/运行面板等）+ 20 个 composable（`usePipeline`、`usePipelinePersistence`、`usePipelineQueue`、`usePipelineTabs`、`useNodeEditing`、`useAutoLayout` 等）+ `api/`、`constants/`、`types.ts`、`datatypes.generated.ts`。执行由 `core/utils/workflowEngine.ts` 驱动。

## 11. 关键数据流

### 11.1 一次生图（参数单路径）

```
前端参数单 → POST /api/generate
 → 校验模板/参数/资产（TaskPreparation）
 → PersistentTaskQueue.submit（queued，立即返回）
 → queue-worker 领取并串行执行
 → AdapterFactory.create(engine_type)
    ├─ comfyui: 上传资产 → ComfyUI /prompt → 轮询/WS → 取回图片
    └─ cloud:   Provider 组 payload → 云端 → 下载/回传
 → ImageService 落盘 data/outputs → WorkflowRun/TaskLog 更新
 → 前端轮询/SSE 刷新节点卡片 → 时光画廊
```

### 11.2 一次 Agent 提议

```
用户消息 → ChatService（上下文装配 + 门链）
 → LLM 输出普通回复 或 ::proposal{...}
 → 前端 proposalParser 解析 → ProposalCard 展示
 → 用户确认 → 前端 apply（改画布/参数单）
 → 执行仍走 11.1（Agent 只有提议权，无执行权）
```

### 11.3 一次资源管家审批

```
用户消息 → StewardChatService（Copilot 会话 source=steward）
 → LLMService.chat_with_tools（Steward 工具集）
 → 只读工具直接执行 → 审计 + artifact 卡
 → 写工具只落 steward_approvals(pending)，审批默认长期有效（不按时间/TTL 自动过期），SSE 推 approval 卡
 → 用户点击批准 → StewardApprovalService.decide
    ├─ model_download_request → steward_jobs → 后台线程下载 .part → 校验 → os.replace
    ├─ model_delete_request → 按审批快照复核路径/大小/mtime → 同盘暂存 → unlink；同步清理 cached_assets
    ├─ workflow_register_request → TemplateScanner + TemplateCRUDService 落库/参数面单
    ├─ workflow_rescan_request → 重扫参数面单
    ├─ config_update_request → GPUConfigService 白名单字段更新
    ├─ host_service_control_request → service=comfyui 时 free_vram 走 ComfyUI /free，start/stop/restart 走宿主 node daemon（5055）；service=llama 时 start/stop/restart 走同一个 daemon
    └─ host_process_stop_request → daemon /process/stop；精确 PID + 进程名校验 + 关键进程保护
    → host_system_status（只读）→ daemon /system 读取 CPU/内存/GPU/磁盘/进程/GPU 占用进程/服务状态
 → 审批/作业/审计状态持久化；拒绝路径零副作用
```

### 11.4 本地推理服务与宿主系统控制

容器内进程无法直接创建或终止 Windows 宿主进程，因此服务启停不交给 backend 猜测：

```
backend 容器 → http://host.docker.internal:5055/control（X-LPort-Token）
 → Windows lport_node_daemon.py（D:\ComfyUI，pythonw.exe，随用户登录启动）
    ├─ service=comfyui
    │  ├─ start   → D:\envs\ComfyUI\python.exe main.py --listen 0.0.0.0 --port 8188
    │  ├─ stop    → taskkill /T /F 匹配 ComfyUI main.py 的 python.exe
    │  ├─ restart → stop → start
    │  └─ status  → 探测 127.0.0.1:8188/system_stats
    └─ service=llama
       ├─ start   → D:\AI\llama\build\bin\llama-server.exe -m models\Qwen3.5-9B-abliterated-Q8_0.gguf -ngl 22 -c 16384 --port 8081
       ├─ stop    → taskkill /T /F 匹配 llama-server.exe + Qwen3.5 模型
       ├─ restart → stop → start
       └─ status  → 探测 127.0.0.1:8081/health
```

- 守护进程绑定 `0.0.0.0:5055`，仅暴露控制口；token 由根 `.env` 的 `LPORT_NODE_CONTROL_TOKEN` 和 `D:\ComfyUI\lport_node_token.txt` 共享。
- 启动脚本 `scripts/install_lport_node_daemon.ps1` 把守护进程复制到 `D:\ComfyUI`，并在当前用户启动文件夹放快捷方式（非管理员会话不能注册计划任务）。
- llama 默认端口 `8081`，避开 L-Port 前端 `8080`；模型是 `D:\AI\llama\models\Qwen3.5-9B-abliterated-Q8_0.gguf`，`-ngl 22`、`-c 16384`、q8_0 KV 缓存。每次启动前应确认 GPU 余量；显存不足会加载失败。
- daemon 不可用时，ComfyUI `start` 明确失败，`stop/restart` 保留 Connector `/lport/api/shutdown` 与 `/lport/api/reboot` 作为降级；llama 没有节点内降级路径。
- daemon `GET /system` 返回宿主 CPU/内存/GPU/磁盘/头部进程、GPU 占用进程和两个服务状态，供 `host_system_status` 只读工具使用；GPU 进程内存来自 `GPU Process Memory(*)\Local Usage` 计数器，是当前本地显存近似值。
- daemon `POST /process/stop` 用于第三方程序释放显存：只接受精确 PID + 预期进程名，执行前用 CIM 二次核对；`System`、`dwm`、`explorer`、`vmmemWSL`、`services`、`lsass` 等关键进程在 daemon 侧硬编码拒绝。它不按进程名模糊匹配，也不批量 kill。

## 12. 配置与部署

### 12.1 环境变量解析顺序（实际行为）

| 场景 | 加载源 | 结果 |
|---|---|---|
| Compose 部署 | 根 `.env` 经 `env_file` + `environment` 注入 | `DEPLOYMENT_MODE=server`，`SERVER_DATABASE_URL` 指向 `lport-mysql` |
| 宿主直跑 | `run.py` 先读 `app/backend/.env`；`config.py` 再尝试 `config/backend.env` | 后者当前不存在，故以 `app/backend/.env` 为准 |
| 默认 | 无 env | `DEPLOYMENT_MODE=desktop` → `instance/lport_desktop.db`（该库已删，勿依赖） |
| Steward 节点控制 | 根 `.env` 的 `LPORT_NODE_CONTROL_URL` / `LPORT_NODE_CONTROL_TOKEN` | backend 经 `host.docker.internal:5055` 调 Windows node daemon |
| Steward llama 探测 | 根 `.env` 的 `LPORT_LLAMA_URL` / `LPORT_LLAMA_START_TIMEOUT_S` | 默认 `http://host.docker.internal:8081`，避开前端 8080 |

### 12.2 Compose

- 唯一合法调用：项目根 + `docker compose --project-directory . -f config/docker-compose.prod.yml ...`。
- `lport-mysql`、`lport-redis` 是项目自有实例；`mysql`/`redis`/`rabbitmq`/`searxng` 属公共 infra（external 网络 `infra`）。
- 后端挂 `infra` + `lport_prod_network` 双网络；`NO_PROXY` 必须含 `mysql,lport-mysql,redis,lport-redis,rabbitmq,searxng,som,host.docker.internal,172.31.160.0/16...`，否则 DB 会被绕去代理。
- 出网代理由 `LPORT_HTTP_PROXY` / `LPORT_HTTPS_PROXY` 注入，默认留空；变量用 `LPORT_` 前缀避免被宿主 shell 同名变量覆盖。

### 12.3 Nginx

`app/frontend/nginx.conf`：静态资源 1 年缓存；SPA fallback `index.html`；`/api/` 反代 `backend:5000`（动态 DNS resolver，防重启 502）；WebSocket upgrade；`proxy_read_timeout 600s`。

## 13. 测试与验证

| 层 | 入口 | 说明 |
|---|---|---|
| 后端单测 | `cd app/backend && PYTHONPATH=. python -m pytest tests/ -q` | 含 `tests/test_steward.py`（下载白名单/审批拒绝零副作用/审批执行委托） |
| 前端单测 | `cd app/frontend && pnpm test:run` | vitest |
| 前端类型/构建 | `pnpm build` | `vue-tsc -b && vite build` |
| Prompt 回归 | `tests/promptfoo/`、`app/backend/tests/promptfoo/` | promptfoo 用例 |
| 闸门 TS | `dsh/plugins/lport-gates/tests/*.spec.ts` | 27 条（闸门 25 + ComfyUI MCP 2） |
| 插件 CLI | `python -m app.plugins.functional.<name>.<node>.plugin --json '{...}'` | 双运行面验证 |

## 14. 外部集成与工具

| 集成 | 位置 | 备注 |
|---|---|---|
| ComfyUI | `infrastructure/adapters/engine/comfyui_adapter.py` + `custom_nodes/ComfyUI-L-Port-Connector` | Connector 注入 JS 加载器 + 工作流/环境桥接 API |
| SoM/MobileSAM | `app/backend/som_worker/`（`server.py`/`worker.py`） | 分割服务，GPU 可选 |
| 云端 Provider | `infrastructure/adapters/engine/providers/` | GPT-Image / Flux / NovelAI / Tsubaki |
| LLM/VLM | `services/ai/llm_service.py`、`api/settings/settings_llm.py` | OpenAI 兼容 + 本地 llama；上下文窗口动态探测 |
| 搜索 | `services/ai/tools/web_search.py`；设置写 `api/settings/settings_search.py` | SearXNG（infra）或 DDG 直连回退 |
| 外部词库 | `third/` + `api/core/anima_assets.py` | Anima 画师/角色索引 |
| DSH harness | `dsh/plugins/lport-gates/` | 0-LLM 闸门 TS 插件；Not 运行时依赖 |

## 15. 定位速查（症状 → 文件）

| 症状 | 先看 |
|---|---|
| 对话不回复/乱调工具/不反问 | `services/ai/copilot/{chat_service,gates,slot_gate,engine_router}.py`；`prompt_loader.py` |
| 生成任务卡住/失败/无产物 | `services/execution/runners/*`、`application/task/task_executor_service.py`、`adapters/engine/*` |
| 模板扫描不到参数 | `services/workflow/template_scanner.py`、`api/core/templates/scan.py` |
| 参数单字段不对 | `param_schema_service.py`、`api/core/param_schemas.py`、`shared/param-sources/registry.ts` |
| 管线节点连线/运行异常 | `features/pipeline/composables/*`、`core/utils/workflowEngine.ts`、`api/core/pipeline_routes.py` |
| 图片打不开/缩略图缺失 | `ImageService`、`api/system/assets.py`、`data/outputs` 挂载 |
| 前端 500/跨域/大文件 | `nginx.conf`、`utils/request.ts`、`MAX_CONTENT_LENGTH` |
| 容器起来但 DB 连不上 | 根 `.env` 的 `SERVER_DATABASE_URL`、`lport-mysql` 健康、`NO_PROXY` |
| 云端出图连不上 | `LPORT_HTTP_PROXY` 未配置、`NO_PROXY` 误伤、Provider payload |
| 搜索设置保存失败 | 未配置 `LPORT_SEARXNG_SETTINGS`（见 §16 第 1 条） |

## 16. 已知不一致与技术债（核对代码后确认）

1. **SearXNG 配置路径外置**：`api/settings/settings_search.py:20` 从环境变量 `LPORT_SEARXNG_SETTINGS` 读取 settings.yml 路径；未设置时保存代理会跳过写盘并返回失败，需部署方显式配置。
2. **`deployment/` 抽象与运行事实不符**：`get_task_queue_type()` 仍声明 server=celery，但 `create_task_queue()` 返回 `PersistentTaskQueue`（独立 queue-worker 消费）；不要按抽象层推断并发模型。
3. **根 `data/` 是旧直跑遗留**（333MB），容器只用 `app/backend/data/`；新产物写根 `data/` 不会出现在前端。
4. **`config/backend.env` 已不存在**：`config.py:12` 的加载是 no-op；宿主直跑以 `app/backend/.env` 为准。
5. **`runs/` 不受 git 管控**：验收脚本只存在本地；换机器/换 clone 后不存在，不能作为团队共享入口。
6. **前端双锁文件并存**：`package-lock.json` 与 `pnpm-lock.yaml` 同时在库；镜像构建用 `npm ci`，本地开发用 `pnpm`，升级依赖需两边同步，否则会漂移。
7. **前端存在两套 UI 体系**（Naive UI + Tailwind/DaisyUI 并存）；新页面先看同 feature 现有实现，不自行引入第三套。
8. **测试目录混杂**：`app/backend/tests/` 同时放 pytest、promptfoo、验收产物；`tests/`（根）不是 pytest 目录。
9. **代码注释里的历史蓝图引用已悬空**：`visual_blueprint_system/anima_family/*`、`app/frontend/src/core/{api,types}/character-resolution.ts`、`app/backend/src/api/core/character_resolution_api.py` 等处的 `docs/C3_*/C4_*`、`docs/POSITIONING.md`、`docs/anima_quality_offensive/*` 指向从未入库的旧蓝图/审计目录。不要据此找文件，也不要新增同类引用；项目文档一律落 `memory/`。
