# AGENTS.md — L-Port Studio 接手说明

> 本文件是本仓库**唯一指令源**：每次 session 自动装载的只有它。`CLAUDE.md` 不存在，别建第二份。
> 阅读顺序：本文件 → `ARCHITECTURE.md` → `app/plugins/README.md`。
> `memory/` 是本地私有的工作记忆，不随仓库分发。
> 文末「行为宪法」§0-§7 仅架构师可改；细则以 `memory/standards/` 原文为准，禁止转述/改写/摘要铁律原文。

## 1. 项目是什么

AIGC 创作领域的**垂直低代码编排平台**：把生图/生视频链路里的工具抽象成节点，拖拽编排；ComfyUI 是它接入的第一个复杂外设。

**核心公式：编排层不关心节点内部是什么，只关心端口契约。**

不是通用低代码（不做 UE/Unity/Node-RED），也不是 ComfyUI 翻版（不做节点生态与模型加载）。

| 项 | 现状 |
|---|---|
| 技术栈 | Flask 3 / SQLAlchemy / MySQL 8.4 / Vue 3 / VueFlow / Pinia / Naive UI / Tailwind 4 + DaisyUI / Vite 8 / pnpm |
| 部署目录（真相源） | 仓库根目录（开发参照：WSL2 + RTX 4070 Ti 12G） |
| 运行形态 | Docker Compose 六服务：`frontend`（Nginx+SPA+反代）/ `backend`（Gunicorn）/ `queue-worker`（独立串行消费）/ `lport-redis`（GPU 探针状态缓存）/ `lport-mysql` / `cloudflared`；**直跑已退役** |
| 端口 | 前端 `8080→80`；backend 容器内 `5000`（不对外）；MySQL 仅 compose 内网 `lport-mysql:3306`；Redis 仅 compose 内网 `lport-redis:6379`；前端 dev 热更 `5174` |
| 执行器 | 持久任务队列 `PersistentTaskQueue`：API 提交入队，独立 `queue-worker` 单 worker 串行消费；Celery/RabbitMQ 不参与任务执行，Redis 仅作 GPU 探针状态缓存 |
| 阶段 | 稳定期裁定仍在生效（`memory/plans/ARCHITECT_STABILIZATION_RULING.md`）：默认不开新功能线，先补现有能力最后一公里；解禁前先问架构师 |

## 2. 职责与边界

| 层 | 管什么 | 代码落点 |
|---|---|---|
| 编排/执行 | 模板扫描、参数单、管线、任务状态机、多引擎分派、执行契约 | `app/backend/src/{services/{workflow,execution,param_schema_service},domain/execution}`、`infrastructure/adapters/engine` |
| Agent | 对话编排、工具集、前置/后置门、Prompt、Skills | `app/backend/src/services/ai/`、`src/skills/` |
| 资源/资产 | 资源管理：本地模型/插件、素材库、元数据、缩略图；云端 API/额度 | `api/system/assets.py`、`api/settings/settings_cloud_engine.py`、`services/media`、`data/libraries` |
| 前端体验 | 11 个 features、11 个 store、管线编辑器 | `app/frontend/src/features/` |
| 外设/插件 | ComfyUI 插件、云端 Provider、外部词库 | `app/plugins/`、`custom_nodes/`、`third/` |

跨项目边界：**方案与 craft 在 SuliAnimeCreator；分发/群侧在 SuliQQBot；L-Port 只负责执行与成品**。跨项目的技能副本不入本仓库。

不碰：别人的库与容器（`lport` 库只归本项目；infra 中间件不归本项目启停）、用户未授权的系统状态。

## 3. 架构硬线

1. **参数单是 Agent 的唯一可见面**：Agent 绝不读 `class_type` / workflow JSON；参数单按 `engine_type` 分派（comfyui / cloud / local）。
2. **插件双运行面等价**：`python -m ...plugin --json` 与 `plugin.execute({...})` 输出 byte-equal；5 条契约见 `app/plugins/README.md`。
3. **API 薄路由**：≤8 行，只做 parse→delegate→return；ORM 只在 Service 层。
4. **依赖方向单向**：`api → services → domain/infrastructure`；`services/` 禁止 `from src.api...`。
5. **单一信源**：HTTP 只走 `utils/request.ts`（SSE/FormData 例外）；主题只走 `themeStore` 三层 token；参数控件只走 `shared/param-sources/registry`；Prompt 只维护 `.md`；插件仓储只走 `plugin_loader`。
6. **执行器持久队列 + 单 worker 串行**：`create_task_queue()` 返回 `PersistentTaskQueue`；API 进程只入队，唯一 `queue-worker` 串行消费。不要再引入 Celery/分布式 worker/多消费线程；若需并发，先走架构师裁定。

## 4. 代码规范

| IF | THEN |
|---|---|
| 写任何新代码 | 过 7 条自检：单一职责 / 完整类型注解 / API≤8 行 / 无反向依赖 / 嵌套≤3 层 / 无裸 `except: pass` / 魔法数字常量化 |
| 写函数签名 | `dict[str, Any]`、`list[dict[str, Any]]`，禁裸 `dict`/`list`；TS 禁 `any`（必要处注原因） |
| 写 Python | 日志用 `global_logger` / `get_task_logger(task_id)`，禁 `print`；时间统一 `datetime.now(timezone.utc)`；DB 操作 try/except + rollback；外部调用必须超时 |
| 写 Vue/TS | Composition API + Pinia（禁 Vuex）；API 封装在 `core/api/`，features 不直接 `fetch`（SSE 除外） |
| 写 UI 图标 | 只用 `lucide-vue-next` + `useIcon().resolveIcon()`；禁 emoji 字符（铁律原文：`memory/standards/IRON_LAWS.md`） |
| 改模块/表/端点/职责 | 同一提交内同步 `ARCHITECTURE.md`；架构图与代码不一致视为缺陷 |
| 加新功能 | 同步写单测（后端 `app/backend/tests/test_<module>.py`；前端 `vitest`） |
| 写辅助脚本 | 先看 `scripts/` 与 `app/backend/scripts/` 有无可复用件，禁止重复造轮子 |
| 写注释/文档 | 只写当前是什么、为什么；禁日期戳、「已修/已上线/临时桥/V2」与事故叙事（历史进 commit） |
| 改 Prompt / Skill | Prompt 6+1 个 `.md` 分轨维护；Skill 必须 YAML front-matter + 显式激活条件；占位符同步 `prompt_loader` 白名单 |
| 涉 DB/schema | 先重读 `memory/standards/DB_SAFETY.md`；迁移脚本幂等，禁整表删除/绕过围栏 |
| 提交前 | `git status --short` 逐行确认；不提交密钥、运行数据、`node_modules`、`.env` |

完整规范与历史耦合债：`memory/standards/CODE_STANDARDS.md`、`AGENT_DISCIPLINE.md`、`PLUGIN_ENGINE_CONTRACTS.md`。

## 5. 目录与代码地图

| 路径 | 是什么 |
|---|---|
| `app/backend/` | Flask 后端；`src/{api,application,domain,services,models,schemas,infrastructure,core,skills,utils}` |
| `app/frontend/` | Vue 3 前端；`src/{features,stores,core,shared,components,router,styles}` |
| `app/plugins/` | 静态插件（`builtin_io` 12 个 + `functional` 8 个 + `external` 1 个）与动态参数单节点 |
| `config/` | `docker-compose.prod.yml`、`.env.production(.example)`、`frontend.env`、ComfyUI 启动参数 |
| `custom_nodes/ComfyUI-L-Port-Connector` | 注入 ComfyUI 的加载器与桥接节点；改后需同步 ComfyUI 侧副本 |
| `app/backend/data/` | 容器 bind 挂载：`uploads/`、`outputs/`、`libraries/`、`blueprint_shards/`（真数据，勿删） |
| `data/`（根） | 旧直跑时代遗留运行数据，现行容器不用；新产物不要写这里 |
| `dsh/plugins/lport-gates` | DSH harness 的 0-LLM 闸门 TS 插件（G1-G5） |
| `scripts/`、`tests/`、`runs/` | 运维脚本 / promptfoo 与方案包 / 本地验收脚本（`runs/` 不受控） |
| `third/` | 外部依赖源码：FreeVideo、anima_assets、external_adapters、sdxl_assets |
| `memory/` | 项目记忆：standards / pitfalls / plans / research / reports / domain / archive |

完整的启动链、37 个蓝图、数据表、执行链、Agent 门链、前端路由：见 **`ARCHITECTURE.md`**。

## 6. 运维入口

```bash
cd <仓库根>

bash cmd.bash start            # 拉起栈 + 前端 dev 热更
bash cmd.bash start --no-dev   # 只拉容器
bash cmd.bash status           # 容器 + dev 状态
bash cmd.bash logs backend     # backend|frontend|queue|tunnel|dev
bash cmd.bash restart backend  # 单服务重启
bash cmd.bash rebuild backend  # 改 Dockerfile/依赖后
bash cmd.bash dev stop         # 停 5174
```

| 入口 | 地址/位置 |
|---|---|
| 前端 | `http://localhost:8080` |
| 健康 | `curl -s http://localhost:8080/api/health`（api + database） |
| 前端 dev | `http://127.0.0.1:5174`，`/api` 经前端容器 Nginx 反代 |
| MySQL | 容器 `lport-mysql`，库 `lport`；宿主端口不发布 |
| 环境变量 | 根 `.env`（Compose 注入）；`app/backend/.env` 仅宿主直跑时用；模板 `config/.env.production` |
| 出网代理 | 容器经 `LPORT_HTTP_PROXY` / `LPORT_HTTPS_PROXY` 出网；内网服务名与私网段在 `NO_PROXY`，勿删 |

Compose 调用约束：必须 `docker compose --project-directory . -f config/docker-compose.prod.yml ...`，否则 `env_file` 解析到 `config/.env` 报错。

### 6.1 工作树边界

- 本目录是公开仓工作树，只承载 `main` 的可公开内容；本地开发/运行环境在独立工作树，不在本目录。
- 不要在本目录启动 Docker/ComfyUI，也不要把本地私有词库、插件或运行数据复制进来。
- 公开提交只在本目录进行；`remote.origin.push` 已限制为 `main`，不要使用 `--all` / `--mirror`。

## 7. 文档与记忆纪律

**四类落点，别开第五类：**

| 落点 | 写什么 | 约束 |
|---|---|---|
| `AGENTS.md`（根） | 给接手 agent 的指令：项目、职责、规范、技能、运维、红线 | ≤300 行，200 行最佳 |
| `ARCHITECTURE.md`（根） | 代码地图与真实架构 | 必须对应当前代码；改架构顺手改它 |
| `memory/` | 项目记忆：规范、踩坑、计划、调研、报告、领域知识 | 先定类再写；过期进 `archive/` 并标时效 |
| 代码注释 | 当前行为与原因 | 不写历史、不写日期 |

规则：

1. 不建第二份同义文档；同一事实只留一处。
2. 正式文档不写过程日志：不写日期戳、「本次/上一版/已修/已上线/复盘」、版本流水与事故叙事。要留的教训直接写成规则。
3. 每份新记忆写完，在 `memory/README.md` 索引加一行；删除/迁移同步改索引。
4. `~/.claude/`、`~/.dsh/`、`~/.codex/`、`~/.local/share/opencode/` 是 harness 私有存储，**不是项目记忆**；项目结论必须落回 `memory/`。
5. 提交前跑 `bash runs/validate_docs.sh`（行数/索引链接/技能 front-matter 校验）。

## 8. 技能

技能是纯 Markdown，与 harness 解耦：任何 CLI 直接读 `SKILL.md`；不再依赖 Claude Code 的自动发现。

| 技能 | 什么时候读 |
|---|---|
| `.claude/skills/coding-core/` | 在 L-Port 写/改任何代码前（7 条自检、分层、工具、Full-Lite 双轨、测试） |
| `.claude/skills/coding-review/` | 审查 L-Port 代码/PR（8 维、✅/⚠️/❌ + blocker，只审不改） |
| `.claude/skills/agent-harness/` | 搭/改 agent 团队与技能架构（本地技能，通常 gitignore） |
| `.claude/skills/agent-skill-generator/` | 从代码库蒸馏技能包（本地技能，通常 gitignore） |

产品侧技能（运行时注入 Agent，不是开发技能）：

| 位置 | 内容 |
|---|---|
| `app/backend/src/skills/` | 6 个模型族基座（anima / cloud_nl / flux / novelai / sdxl / tsubaki）+ `intent-expander` + `params` |
| `dsh/profile/lport/skills/` | 8 个运行时技能：总管/显存资源/模型路由/提示词桥/模型策展/工作流/异常/插件；由 `scripts/sync-skills.sh` 从 Agent-Skills 同步，正文不在本仓 |
| `app/plugins/functional/visual_blueprint_system/` | VBS：意图/视觉/检索审查/组装 + 各模型族转写器 + 角色表/漫画分页/Anima 专用节点 |
| `app/plugins/functional/story_text/`、`prompt_vision/`、`seg_prompt/`、`video_prompt/`、`h3_prompt/` | 故事文本、图像描述、分段提示、视频提示词（PixAI/H3） |
| `app/plugins/functional/pipeline_static_reviewer/` | Phase A 静态审查（14 linter / Proposal 回路，温冻结） |

Skill 写法与 Prompt 分轨：`memory/standards/AGENT_TOOL_DISCIPLINE.md`。

## 9. 内容边界（公开版）

公开仓库只包含通用创作与安全内容能力；私有部署专用规则和文本不随仓库分发。

## 10. 行动红线

1. **不自行重启服务**：容器/dev 的启停由架构师操作；确需重启先说明影响并等确认。
2. **不擅自 commit/push**；要推先跑 `cmd.bash check` 口径的自检，确认无密钥与运行数据。
3. **破坏性操作先停**：DROP/整表 DELETE/改 schema/删文件/覆盖配置 → HALT 上报（宪法 §2）。
4. **密钥只进 `.env`**：不硬编码、不进日志、不进文档；日志只露前 4 后 4 位。
5. **烧钱先报预算**：Mage 宝石、NovelAI Anlas、按次计费 API，先报「次数 × 单价 × 总计」，批准再跑。
6. **不编造**：代码事实必须本次读过并带 `文件:行号`；查不到就说不知道，「读不到」≠「没有」。
7. **不静默降级**：失败要报错留痕，禁止假装成功或悄悄换模型/通道。
8. **不碰别人的东西**：其他项目库/容器/runtime 目录只读；`lport` 库只归本项目写。
9. **不跳过验证**：没跑测试/没看日志/没验证就报「应该没问题」视为缺陷。
10. **判不准就收紧**：内容与安全边界 fail-closed；宁可少说不可错说。

## 11. 接手第一小时

```bash
# 1. 看现状
docker ps --format '{{.Names}}\t{{.Status}}' | grep lport
curl -s http://localhost:8080/api/health

# 2. 看地图与记忆索引
sed -n '1,80p' ARCHITECTURE.md
cat memory/README.md

# 3. 改前定位（症状 → 落点）
#    对话/工具/门 → services/ai/copilot/{chat_service,gates,engine_router}.py
#    生成任务失败 → services/execution/runners + infrastructure/adapters/engine
#    模板/参数单 → services/workflow + api/core/templates
#    前端页面/交互 → app/frontend/src/features/<feature>
#    容器/端口/代理 → config/docker-compose.prod.yml + cmd.bash
```

**禁止**：不看代码就信旧文档；不查现场数据就猜；没预算就调付费 API；没验证就说「应该没问题」。

## 12. 交付与验证

- 后端：`cd app/backend && PYTHONPATH=. python -m pytest tests/test_<module>.py -q`；全量 `pytest tests/ -q`。
- 前端：`cd app/frontend && pnpm test:run`；类型/构建 `pnpm build`（`vue-tsc -b && vite build`）。
- 插件：`python -m app.plugins.functional.<name>.<node>.plugin --json '{...}'` 验证 CLI 面。
- 汇报四段式：**做了什么 / 通过了什么测试（路径+行号）/ 遇到什么问题 / 需要架构师裁定什么**。
- 自评「已完成」必须有测试依据；无测试标「待测试」；范围外改动（包括一行）单独列出。

---

## 13. 行为宪法（§0-§7）

全文逐字维护在 `memory/standards/EXECUTION_CONSTITUTION.md`：每次会话最先读，冲突时以它为准；本文件不转述、不改写。

启动自检：① 已读宪法 ② 有架构师指令或蓝图 ③ 涉库先读 `DB_SAFETY.md` ④ 一句话复述边界。

执行侧三条硬记忆：**你是执行侧不是决策侧**（§0）；**代码事实必须本次读过并带 `文件:行号`**（§1）；**破坏性操作、真实库、同一报错 3 次修不好 → HALT 上报**（§2）。
