<div align="center">
  <a href="https://math89423-star.github.io/lport-studio/">
    <img src=".github/assets/readme/hero.webp" alt="L-Port Studio · AIGC 编排剧场" width="100%" />
  </a>
</div>

<h1 align="center">L-Port Studio</h1>

<p align="center">
  <b>把 AIGC 创作链路，编排成一场演出。</b><br />
  <sub>垂直低代码 · 多引擎混编 · ComfyUI 是第一位外设 · Agent 与创作者同台</sub>
</p>

<p align="center">
  <a href="LICENSE"><img alt="License" src="https://img.shields.io/badge/License-MIT-53e2c6?style=flat-square" /></a>
  <a href="https://math89423-star.github.io/lport-studio/"><img alt="Showcase" src="https://img.shields.io/badge/Showcase-GitHub_Pages-18b6a2?style=flat-square" /></a>
  <a href="https://github.com/math89423-star/lport-studio/actions/workflows/ci.yml"><img alt="CI" src="https://github.com/math89423-star/lport-studio/actions/workflows/ci.yml/badge.svg" /></a>
  <img alt="Vue 3.5" src="https://img.shields.io/badge/Vue-3.5-42B883?style=flat-square&logo=vuedotjs&logoColor=white" />
  <img alt="TypeScript 5.9" src="https://img.shields.io/badge/TypeScript-5.9-3178C6?style=flat-square&logo=typescript&logoColor=white" />
  <img alt="Flask 3" src="https://img.shields.io/badge/Flask-3-000000?style=flat-square&logo=flask&logoColor=white" />
  <img alt="Python 3.13" src="https://img.shields.io/badge/Python-3.13-3776AB?style=flat-square&logo=python&logoColor=white" />
  <img alt="MySQL 8.4" src="https://img.shields.io/badge/MySQL-8.4-4479A1?style=flat-square&logo=mysql&logoColor=white" />
  <img alt="ComfyUI" src="https://img.shields.io/badge/ComfyUI-外设-FF6B6B?style=flat-square" />
</p>

<p align="center">
  <a href="https://math89423-star.github.io/lport-studio/"><b>展示页</b></a>　·　
  <a href="#quick-start">快速开始</a>　·　
  <a href="#what">能编排什么</a>　·　
  <a href="#highlights">八个支点</a>　·　
  <a href="#stage">舞台结构</a>　·　
  <a href="#docs">文档罗盘</a>　·　
  <a href="#license">许可证</a>
</p>

> L-Port 是 AIGC 创作领域的**垂直低代码编排平台**。它把生图 / 生视频链路中的工具抽象成可编排节点，拖拽即用；ComfyUI 是它接入的第一位复杂外设，云端 Provider 是第二类执行面。
>
> **编排层不关心节点内部是什么，只关心端口契约。**

<div align="center">
  <a href="https://math89423-star.github.io/lport-studio/#demo">
    <img src="docs/showcase/assets/lport-tour-poster.webp" alt="L-Port Studio 37 秒产品漫游：画布、队列、资产、参数单、成果编排" width="880" />
  </a>
  <br />
  <sub><b>37 秒产品漫游</b>　·　真实 UI 实拍　·　<a href="docs/showcase/assets/lport-tour.mp4">MP4</a>　·　<a href="https://math89423-star.github.io/lport-studio/#demo">在线播放</a></sub>
</div>

<div align="center">
  <a href="docs/showcase/assets/demo-outcome.mp4">
    <img src="docs/showcase/assets/demo-outcome.gif" alt="成果编排演示：一句话 → 节点逐个生成 → 验收完成 → 论文 / PPT 预览" width="760" />
  </a>
  <br />
  <sub>成果编排 · 一句话 → 节点逐个生成 → 11 个验收点 → 论文 / PPT 预览　·　<a href="docs/showcase/assets/demo-outcome.mp4">MP4</a></sub>
</div>

---

## 序 · 不是万能钥匙

**L-Port 不是通用低代码平台。** 不做 UE / Unity / Node-RED 那种「什么都能编排」的事。

**L-Port 也不是 ComfyUI 的翻版。** ComfyUI 的节点、模型与执行都在自身生态内闭环；L-Port 站在它之上，只编排 AIGC 创作链路，把本地 GPU 与云端 API 放进同一张画布。

| 维度 | ComfyUI | L-Port |
| --- | --- | --- |
| **节点来源** | ComfyUI 自定义节点生态 | AIGC 链路中任何满足 IO 契约的工具 |
| **执行引擎** | ComfyUI 单进程 | 多引擎混编（本地 GPU + 云端 API） |
| **调度粒度** | ComfyUI 内部队列 | 跨机器、跨引擎的 AIGC 任务编排 |
| **信息暴露** | 全部参数可见 | 参数单：有损压缩为 Agent 可消费的关键参数 |
| **Agent 消费** | 原始 workflow JSON | 结构化参数表（token 友好） |
| **目标用户** | ComfyUI 深度用户 | 通过编排复用创作流程的 AIGC 创作者 |

<a id="quick-start"></a>

## 第一幕 · 入场方式（快速开始）

```bash
# 全栈：容器 + 前端 dev 热更
bash cmd.bash start             # 前端 http://localhost:8080，dev http://127.0.0.1:5174
bash cmd.bash start --no-dev    # 只拉容器
bash cmd.bash status            # 容器与 dev 状态
bash cmd.bash logs backend      # backend | frontend | queue | som | tunnel | dev
```

生产部署：

```bash
cp config/.env.production .env
docker compose --project-directory . -f config/docker-compose.prod.yml up -d
```

> 必须带 `--project-directory .`。MySQL 与 Redis 由仓库自有 `lport-mysql` / `lport-redis` 提供；RabbitMQ / SearXNG 属服务器级公共 infra，不由本仓库启停。外部 ComfyUI 也不在 Compose 内，由 GPU 机器提供（默认 `:8188`）。

只跑测试：

```bash
cd app/backend  && PYTHONPATH=. python -m pytest tests/ -q
cd app/frontend && pnpm test:run && pnpm build
```

独立运行一个插件（双运行面的 CLI 面）：

```bash
python -m app.plugins.functional.visual_blueprint_system.intent_blueprint.plugin \
  --json '{"user_intent_text":"一个穿红裙子的女孩在樱花树下","task_mode":"general"}'
```

<a id="what"></a>

## 第二幕 · 能编排什么

<div align="center"><sub>AIGC 创作链路中的工具　→　抽象为节点　→　拖拽编排</sub></div>

<br />

| 节点族 | 在舞台上做什么 | 例子 |
| --- | --- | --- |
| **意图理解** | 将文字意图 / 参考图片编码为结构化的 Visual Blueprint IR | intent / vision |
| **提示词转写** | 将 IR 按目标引擎转写为专用 prompt | Cloud 中文导演式 / Flux 自然语言 / SDXL 英文标签 |
| **生图引擎** | 本地或云端执行生成 | ComfyUI（SDXL / Flux）、GPT-Image、Flux、NovelAI、Tsubaki |
| **图像后处理** | 超分、风格迁移、人脸修复、背景替换 | upscale / style / face / background |
| **资产管理** | 入库、打标签、去重检索 | 时光画廊 |
| **流程控制** | 条件分支、人工审批阻断、等待外部信号 | gate / proposal / resume |
| **下一站** | 视频生成、动态分镜编排、多镜头一致性 | video / storyboard |

<div align="center">
  <img src=".github/assets/readme/ui-deconstruct.webp" alt="在画布上把一条意图拆成可执行节点" width="880" />
  <br />
  <sub>拆解台：参考图 → 视觉 IR → 多引擎转写；前端入口已收起，能力保留在 <code>visual_blueprint_system</code></sub>
</div>

<a id="highlights"></a>

## 第三幕 · 八个支点

> 不是功能清单的堆叠，而是同一条创作链路上的八个支撑点：能编排、能复用、能被 Agent 读懂，也能被工程验证。

<table width="100%">
  <tr>
    <td width="50%" valign="top"><sub>01 · 编排画布</sub><br /><b>VueFlow 多标签管线</b><br /><sub>27 个视图组件 + 20 个 composable；拖拽连线、队列执行、草稿持久化、自动布局。</sub></td>
    <td width="50%" valign="top"><sub>02 · 参数单</sub><br /><b>Agent 只读参数，不读 JSON</b><br /><sub>Workflow JSON → 参数单，100:1 有损压缩；按 <code>engine_type</code> 分派，Agent 永不接触 <code>class_type</code>。</sub></td>
  </tr>
  <tr>
    <td width="50%" valign="top"><sub>03 · 插件</sub><br /><b>双运行面，byte-equal</b><br /><sub>12 个 IO + 8 个功能 + 1 个外部插件；CLI 与节点图执行输出一致；5 条硬契约。</sub></td>
    <td width="50%" valign="top"><sub>04 · 多引擎</sub><br /><b>本地 GPU × 云端 API</b><br /><sub><code>AdapterFactory</code> 按 <code>engine_type</code> 路由；ComfyUI / GPT-Image / Flux / NovelAI / Tsubaki 共用同一任务面。</sub></td>
  </tr>
  <tr>
    <td width="50%" valign="top"><sub>05 · 蓝图</sub><br /><b>Visual Blueprint System</b><br /><sub>~18 个节点：Intent / Vision / 检索审查 / 组装 + 9 族转写器 + 角色表 / 分页 / Anima；Sanitizer 0 LLM，Critic 1 LLM。</sub></td>
    <td width="50%" valign="top"><sub>06 · Agent</sub><br /><b>Full / Lite 双轨</b><br /><sub>6 域意图分类；31 + 31 + 12 工具；7 条防编造铁律；8 个运行时 Skills；只有提议权，执行权归编排层。</sub></td>
  </tr>
  <tr>
    <td width="50%" valign="top"><sub>07 · 执行</sub><br /><b>持久队列，单 worker 串行</b><br /><sub><code>PersistentTaskQueue</code> 提交只入队；<code>queue-worker</code> 独立消费；三定律：串行、多输入等齐、上游异常 → 下游 <code>SKIPPED</code>。</sub></td>
    <td width="50%" valign="top"><sub>08 · 规模</sub><br /><b>39 蓝图 · 24 表 · 7 服务</b><br /><sub>39 个 API 蓝图 / 40 次注册；24 张表（含 Steward 3 张）；7 个 Compose 服务；前端 17 个 features / 11 个 store。</sub></td>
  </tr>
</table>

<div align="center">
  <sub>◈　7 services　·　39 blueprints　·　24 tables　·　12 + 8 + 1 plugins　·　31 + 31 + 12 tools　·　Steward approval gateway</sub>
</div>

<details>
<summary><b>展开完整角色名册 · 12 个核心模块</b></summary>

<br />

| 模块 | 职责 | 状态 |
| --- | --- | --- |
| **资源管理** | 本地模型/LoRA/插件库存与元数据；云端平台 API、启用状态与额度探测 | 运行中 |
| **工作流静态扫描** | ComfyUI JSON 解析 → 暴露参数识别 → 参数单生成 → 模板入库 | 运行中 |
| **参数单运行盲投** | 按 `engine_type` 分派 ComfyUI / Cloud / Local，Agent 不读 `class_type` | 运行中 |
| **节点化管线编排** | VueFlow 多标签画布、拖拽连线、20 个 composable、队列执行、草稿持久化 | 运行中 |
| **节点插件体系** | 静态插件（PluginBase + CLI 双运行面）+ 动态插件（ParamSchema 节点）、5 条硬契约 | 运行中 |
| **Agent 模块** | Full / Lite 双轨、6 域意图分类、3 层工具注册、7 条防编造铁律、8 个运行时 Skills | 运行中 |
| **云端 Provider** | CloudAdapter 单入口 + Provider 分层（GPT-Image / Flux / NovelAI / Tsubaki） | 运行中 |
| **Visual Blueprint System** | ~18 节点：Intent / Vision / 检索审查 / 组装 + 9 族转写器 + 角色表 / 分页 / Anima | 运行中 |
| **静态审查（Phase A）** | 14 linter rules / 31 测试 / Proposal 决策回路 | 代码保留 · 温冻结 |
| **色彩主题体系** | 三层 Token（色板 → 双主题 → 语义）、Naive UI 动态主题 | 运行中 |
| **统一 HTTP 层** | `utils/request.ts` 为唯一信源，全项目 27 文件迁移完成 | 运行中 |
| **API → Service 分层** | 30+ Service 类、统一响应 `ok()` / `fail()`、裸 `Model.query` 清零 | 运行中 |

</details>

<a id="stage"></a>

## 第四幕 · 舞台结构

<div align="center">
  <img src=".github/assets/readme/stage.webp" alt="L-Port · 节点舞台" width="100%" />
  <br />
  <sub>意图 → 参数单 → 引擎 → 产物：一条可以被拖拽、复用、巡检的创作链路。</sub>
</div>

<br />

```mermaid
flowchart TB
    U["文字意图 / 参考图"] --> C["Copilot · Intent → Plan"]
    C --> IR["Blueprint IR · Sanitizer 0 LLM · Critic 1 LLM"]
    IR --> T["Translator · 9 族"]
    T --> PS["参数单节点"]
    PS -->|comfyui| CA["ComfyUIAdapter"]
    PS -->|cloud| CL["CloudAdapter"]
    PS -->|local| LL["LLMService"]
    CA --> G["节点卡片 / 时光画廊"]
    CL --> G
```

当前形态是 Docker Compose 七服务；直跑已退役，后端固定容器内 `5000`，对外统一经前端 Nginx 反代。

| 服务 | 在舞台上的位置 | 端口 |
| --- | --- | --- |
| `lport_frontend` | Nginx：SPA + `/api` 反代 + WebSocket upgrade | `8080 → 80` |
| `lport_backend` | Flask 3 + Gunicorn：路由、入队、Agent；不执行任务 | 容器内 `5000` |
| `lport_queue_worker` | 持久队列唯一消费者：单 worker 串行执行 | — |
| `lport_som` | MobileSAM：分割服务（GPU 可选） | 容器内 `8001` |
| `lport-redis` | GPU 探针状态共享缓存；不参与任务队列 | 容器内 `6379` |
| `lport-mysql` | MySQL 8.4：项目自有实例，独立卷 | 容器内 `3306` |
| `lport_cloudflared` | Cloudflare Tunnel：公网入口，隐藏宿主 IP | `frontend:80` |

> `local` 分支走 `LLMService`，用于 Agent 推理，不经过引擎适配器。

## 第五幕 · 核心机制

### 参数单：把工作流折叠成 Agent 能读的剧本

| 层 | 解决什么 | 结果 |
| --- | --- | --- |
| **Agent 经济性** | ComfyUI workflow JSON 动辄几千行 | 参数单 **100:1** 有损压缩，只保留决策关键参数 |
| **语义隔离** | Agent 依赖 ComfyUI 内部结构才能调参 | Agent 不需要知道「K 采样器节点 #47 的 `denoise`」，只需要「降噪强度 0.7」 |
| **异构调度** | 任务锁死在单机、单引擎 | 参数单把 workflow 抽象为统一 IO 契约，调度器才能在不同 GPU 间迁移任务 |

### 双运行面：台上台下，同一套台词

```bash
python -m app.plugins.<name>.plugin --json '{...}'   # 台下：CLI 独立运行
plugin.execute({...})                                # 台上：节点图执行
```

> 两条路径 **byte-equal**。每个插件可独立测试、独立部署；新增插件必须同时补 CLI 与节点两侧测试。

### 执行三定律

| # | 法则 |
| --- | --- |
| **①** | **串行** — 工作流节点按序执行 |
| **②** | **等齐** — 节点所有输入就绪后才触发 |
| **③** | **不部分执行** — 上游异常 → 下游 `SKIPPED`，故障向下传播 |

### Agent 的边界：提议，不越权

```text
用户消息 → ChatService（上下文装配 + 门链）
         → LLM 输出普通回复 或 ::proposal{...}
         → 前端 ProposalCard 展示
         → 用户确认 → 前端应用改动
         → 执行仍走编排层
```

> Agent 只有提议权，没有执行权。参数列举与槽位门在进入 LLM 之前拦截，联网门按模型档位收窄工具面。

## 间幕 · 剧目单（可复现场景）

> 不虚构产出，只把四条真实链路写成剧本。每一出都对应仓库里的模块与页面；按「入场 → 编排 → 落幕」读，就像翻一册演出节目单。

<table width="100%">
  <tr>
    <td width="50%" valign="top">
      <sub>◈ <b>CASE 01</b> · 第一出</sub><br />
      <b>一张立绘，拆成多份可执行剧本</b><br />
      <sub>
        <b>入场</b>　一张紫发少女立绘<br />
        <b>编排</b>　Vision → Intent Blueprint → SDXL Family → 参数单<br />
        <b>落幕</b>　多个改写方向 + 1 份可执行参数单，入时光画廊
      </sub>
    </td>
    <td width="50%" valign="top">
      <sub>◈ <b>CASE 02</b> · 第二出</sub><br />
      <b>一句话，交给云端剧组</b><br />
      <sub>
        <b>入场</b>　「雨夜的成都街头，撑透明伞的少女」<br />
        <b>编排</b>　Copilot → Intent → Cloud NL → CloudAdapter<br />
        <b>落幕</b>　导演式提示词 + 成图落盘，换引擎只换 Translator
      </sub>
    </td>
  </tr>
  <tr>
    <td width="50%" valign="top">
      <sub>◈ <b>CASE 03</b> · 第三出</sub><br />
      <b>GPU 掉线，演出不中断</b><br />
      <sub>
        <b>入场</b>　ComfyUI 节点心跳丢失<br />
        <b>编排</b>　PersistentTaskQueue（queued）→ queue-worker → TaskExecutor → GPURouter<br />
        <b>落幕</b>　迁移到可用 GPU；无节点则明错失败，下游 SKIPPED
      </sub>
    </td>
    <td width="50%" valign="top">
      <sub>◈ <b>CASE 04</b> · 第四出</sub><br />
      <b>导演助理只提议，不抢方向盘</b><br />
      <sub>
        <b>入场</b>　「帮我把这张图改成 SDXL 可用版本」<br />
        <b>编排</b>　ChatService 门链 → LLM → ::proposal → ProposalCard<br />
        <b>落幕</b>　用户确认后应用；执行仍走编排层，Agent 不直连引擎
      </sub>
    </td>
  </tr>
</table>

> 第一出的拆解能力仍保留在 `vision_blueprint` 后端与视觉 IR 契约中；前端入口已收起，后续以技能形式接入。其余三出是同一套模块的组合场景。链路均为仓库现有模块，不预置虚构的 Demo 数据，实际复现取决于你的引擎与 Provider 配置。

## 第六幕 · 技术谱系

| 层 | 技术 |
| --- | --- |
| **前端** | Vue 3.5 · TypeScript 5.9 · Vite 8 · Pinia 3 · VueFlow · Naive UI · Tailwind 4 + DaisyUI |
| **后端** | Python 3.13 · Flask 3 · Gunicorn · SQLAlchemy 2 · Pydantic v2 |
| **数据** | MySQL 8.4（`lport-mysql` 自有实例，独立卷） |
| **运行** | Docker Compose 七服务 · Nginx · Cloudflare Tunnel |
| **AI** | OpenAI 兼容 LLM / 本地 llama / SearXNG；ComfyUI / GPT-Image / Flux / NovelAI / Tsubaki |

## 公开核心 · 可复核基准

[`packages/task-core`](packages/task-core/) 是从平台拆出的独立持久队列：lease、重试、幂等完成、依赖失败传播。它不依赖 Flask / MySQL / Redis / GPU，11 条测试可从干净 checkout 直接跑。

| 基准 | 结果 |
|---|---|
| 合成队列 / 1,000 tasks | **4,821 tasks/s**；enqueue 76.86 ms，drain 207.42 ms |
| 故障传播 / 100-task chain | 根任务失败 **1 failed / 99 skipped**，12.94 ms |
| lease 恢复 / 100 tasks | 0.64 ms 全部重新入队 |
| 真实 GPU / ComfyUI | RTX 4070 Ti · 1024×1024 · 28 steps；7/7 完成，热态 **P50 9.19 s / P95 9.77 s**，冷启动 16.39 s |
| 进程崩溃 / SIGKILL | worker 在 handler 中途被杀，lease 过期后 **2.08 s** 回到 queued 并完成；attempts 2/3；副作用执行 2 次，按 at-least-once 处理 |
| 单图成本口径 | 执行段 8.315 s；串行约 **391.7 张/小时**；按 ¥2/GPU·h 约 **¥0.0051/张**（不含存储/网络/闲置） |

可视化与完整口径：[**Task Core Lab**](https://math89423-star.github.io/lport-studio/task-core/) · [GPU-E2E.md](packages/task-core/bench/GPU-E2E.md) · [FAULT-INJECTION.md](packages/task-core/bench/FAULT-INJECTION.md) · [RESULTS.md](packages/task-core/bench/RESULTS.md)

> 合成数字是无 handler 的本地队列基准；GPU 数字是单 worker、串行、真实模型端到端。两者都不是生产吞吐或 SLA 承诺。

## 开发状态

| 项 | 状态 |
| --- | --- |
| 前端测试 | 11 文件 / 98 用例全绿；`vue-tsc -b && vite build` 通过 |
| 后端测试 | `pytest tests/ -q` → **930 passed / 24 skipped / 78 xfailed，0 failed**。78 项是停在重构前契约上的已知漂移（私有 helper 改名、`web_search` 返回值改 dataclass、部署模式兼容层退役等 22 个文件），逐条登记在 `app/backend/tests/known_drift.py`，修好一项删一行 |
| 运行态 | Compose 七服务全部 healthy；`/api/workflows/`、`/api/tasks/`、`/api/system/gpus/` 冒烟通过 |

> 后端套件能完整跑完（约 1.7 分钟）。`xfail` 不是把红灯藏起来：账本与被测代码同库同评审，新增失败不会被吞，存量债务也看得见。
>
> 提交前快速自检：`bash scripts/test-core.sh`。它只跑 78 条核心用例（队列、任务实体、工作流转换、插件契约、API system），不依赖外部 LLM、ComfyUI、GPU 或运行中的后端。

<a id="docs"></a>

## 幕后 · 文档罗盘

| 文档 | 用途 |
| --- | --- |
| [`AGENTS.md`](AGENTS.md) | 接手 Agent 的唯一指令源：职责、规范、技能、运维、红线 |
| [`ARCHITECTURE.md`](ARCHITECTURE.md) | 项目架构地图（唯一信源）：启动链、蓝图、数据表、执行链、前端路由 |
| [`app/plugins/README.md`](app/plugins/README.md) | 插件编写 5 条硬契约 |
| [`packages/task-core`](packages/task-core/) | 独立可运行的持久任务队列核心（11 条测试 + 可复现基准） |
| [`docs/showcase/`](docs/showcase/) | 展示页源码（GitHub Pages 部署源） |

## 终幕 · 设计理念

> 把「文字意图」和「参考图片」统一编码为可编排的视觉蓝图只是第一步。
>
> 真正的目标是：让任何有标准 IO 的工具都能成为节点，让 Agent 能巡检并改进整条编排链路。
>
> Prompt 是蓝图的下游产物，ComfyUI 是编排平台的一个执行器。
>
> **编排层不关心节点内部是什么，只关心端口契约。**

## 贡献

- 新增插件请先读 [`app/plugins/README.md`](app/plugins/README.md)，CLI 与节点两面必须同时有测试。
- 提交前跑：`cd app/frontend && pnpm test:run && pnpm build`、`cd app/backend && PYTHONPATH=. pytest tests/ -q`。
- 涉及 `.env`、密钥、代理、模型路径的改动，一律走环境变量，不要把本机路径写进代码。
- CI：前端与后端 job 都是阻塞项——前端 98 用例 + 构建，后端 pytest 0 failed；新增红灯会直接挡合并，存量漂移在账本里可查。

<a id="license"></a>

## 终章 · 许可证

本项目以 [MIT License](LICENSE) 发布。

`third/` 下的第三方词库与数据集版权归各自来源所有，再分发前请核对原项目的授权条款。

<br />

<div align="center">
  <i>“We don't generate images. We orchestrate the pipelines that generate images.”</i>
</div>

<br />

<div align="center">
  <sub>原创主视觉与舞台插画由 Seedream 5.5 生成 · 实机截图来自本地运行实例</sub>
</div>

---

<div align="center">
  <sub><b>L-Port</b> · AIGC 编排剧场　|　把创作流程，变成可以复用的资产。</sub>
</div>
