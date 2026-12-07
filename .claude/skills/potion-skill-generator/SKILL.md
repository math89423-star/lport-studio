---
name: potion-skill-generator
description: 分析任意代码库并生成定制技能包（coding/review/Q&A skills + agents + 共享 guidelines），全部以目标项目的真实架构与模式为依据。当用户要求生成技能、创建 agents、做技能包、分析仓库、打包代码库知识、创建开发工作流时使用；也触发于 refresh skills、更新技能包、重新分析这个代码库。
effort: high
argument-hint: "[project-root-path]"
allowed-tools: Read, Write, Edit, Glob, Grep, Bash, Agent, AskUserQuestion
---

# Codebase Skill Generator（potion-skill-generator）

> 职责边界：本文件管「从代码库蒸馏技能包」的 5 阶段流水线与交付；单项目手写纪律归 `code-writing` / `code-review`；搭 agent 团队 harness 归 `harness`。各阶段细节按需读 `references/phases.md` 对应 §，schema 按需查 `references/output-schemas.md`，不要预读全文。

## 激活条件

| IF | THEN |
| --- | --- |
| 用户要为某代码库生成定制技能/agents/guidelines | 走 5 阶段流水线 |
| 用户要 refresh / 更新技能包 / 重新分析 | 走 Refresh 模式，不从零重生成 |
| 检测到已有 `.skill-gen-workspace/state.json` | 读状态，提议从第一个未完成 Phase 续跑 |
| 只想问代码库问题（已有 potion-ask） | 不触发本文件 |

## 产出物

| 产出 | 用途 |
| --- | --- |
| `guidelines.md`（或 `guidelines/`） | 共享代码库知识：架构 / 模式 / 约定 |
| `skills/ask/SKILL.md` | 代码库问答 |
| `skills/plan/SKILL.md` | 动手前的实现方案设计 |
| `skills/implement/SKILL.md` | 按项目模式实现功能 |
| `skills/review/SKILL.md` | 按项目标准审查 |
| `agents/explorer.md` | 只读导航 |
| `agents/planner.md` | 复杂功能设计 |
| `agents/implementer.md` | 限定项目约定的写码 agent |
| `agents/reviewer.md` | 基于真实模式的审查清单 agent |
| `agents/reviewers/` | 专项审查子 agent（大项目可选） |
| `test-prompts.md` | 评估用样例 prompt |

## 流水线总览

```
Phase 1 DISCOVER   → module-mapper        → module-map.json
Phase 2 EXPLORE    → module-explorer 批量  → 逐模块 profile
Phase 3 SYNTHESIZE → pattern-synthesizer  → guidelines
Phase 4 GENERATE   → skill-writer         → 技能包
Phase 5 EVALUATE   → evaluation agents    → 测试结果 + 迭代
```

每阶段产物落 workspace，用户可随时检查、纠正、续跑。

## 快速上下文

!`ls -la | head -20`
!`git log --oneline -5 2>/dev/null || echo "Not a git repo"`
!`cat README.md 2>/dev/null | head -5 || echo "No README"`

## 硬规则（IF → THEN）

| IF | THEN |
| --- | --- |
| 确定项目根 | 用 `$ARGUMENTS`（如 `/potion-skill-generator /path/to/project`）；没给就用当前目录 |
| 起手 | 建 `{project_root}/.skill-gen-workspace/`，按 `references/output-schemas.md § State` 初始化 `state.json` |
| 每个 Phase 开始/结束 | 更新 `phases.N.status`（in_progress/completed/failed/skipped）与时间戳、`output_file`、`error`；总是更新 `updated_at` |
| Phase 失败重试 | 保留已成功的 profile 复用，只重跑失败单元 |
| 到达某 Phase | 只读 `references/phases.md` 的该 §；schema 需要时才查 output-schemas.md |
| 每个 Phase 边界 | 先展示发现摘要（表/列表），再用 `AskUserQuestion` 过门；用户说「just do it」就跳过门直接跑 |
| 门控深度 | 按单条发现的置信度定，不按整 Phase：高（标准模式/边界清晰/文档全）摘要即过；中（有歧义/模式混杂）列问题等回复；低（架构异常/模式冲突/无文档）详细展示并要显式批准 |
| 交付前 | 扫目标路径冲突；有冲突给四选项：备份后装 / 覆盖 / 合并（仅 guidelines.md）/ 取消 |

## Setup 与 state.json

```json
{
  "started_at": "<ISO 8601>", "updated_at": "<ISO 8601>",
  "project_root": "<absolute path>",
  "phases": {
    "1": { "status": "pending", "started_at": null, "completed_at": null, "output_file": null, "error": null },
    "2": { "status": "pending", "started_at": null, "completed_at": null, "output_file": null, "error": null, "module_statuses": {} },
    "3": { "status": "pending", "started_at": null, "completed_at": null, "output_file": null, "error": null },
    "4": { "status": "pending", "started_at": null, "completed_at": null, "output_file": null, "error": null },
    "5": { "status": "pending", "started_at": null, "completed_at": null, "output_file": null, "error": null }
  },
  "user_choices": {
    "selected_outputs": [], "skip_evaluation": false, "delivery_mode": "standalone",
    "guidelines_mode": null, "stack_mode": null, "stacks": []
  }
}
```

## Phase 1 模块发现

委派 module-mapper 扫描结构返回 JSON 模块图；完整流程（含用户确认步）读 `references/phases.md § Phase 1`。模块数不是目标，由代码库真实结构决定（平行兄弟枚举读 `references/phases.md § Phase 1`）。

### 栈检测（Phase 1 → 2 之间）

| 步 | 规则 |
| --- | --- |
| 分组 | 按已确认模块图的 `language` 字段聚类 |
| 阈值 | 一组 ≥2 模块或 ≥20 源文件才算 stack；不足的标 minor 并入共享约定 |
| 定模式 | 1 个 stack → `stack_mode: "single"`；≥2 → `"multi"` |
| 起名 | `{language}-{role}`：路径含 backend/server/api/worker → backend；frontend/web/app/client/ui → frontend；infra/deploy/terraform → infra；角色不明只用语言名（如 `python-backend`） |
| 探测框架 | Python 读 pyproject.toml/requirements.txt；TS 读 package.json；Go 读 go.mod；存 `stacks[].frameworks` |
| 落盘并展示 | 更新 state.json，向用户展示栈分析（各栈模块与框架 + stack mode），再启 Phase 2 |

## Phase 2 模块探索 + 文档发现 + PR 审查挖掘

探索清单：有 `submodules` 的模块逐子模块独立探索（不探父级）；无子模块的探模块本身。

| IF | THEN |
| --- | --- |
| 启 agent 前 | 探测 PR 平台：`gh repo view --json nameWithOwner` 成功 → github；否则 `glab repo view` 成功 → gitlab；都失败 → 跳过 pr-review-miner |
| Track A 模块探索 | module-explorer 分批并发；一批完成立即启下一批，不等 Track B；doc-scanner 与 git-workflow-scanner 进第一批 |
| Track B PR 挖掘 | 平台探测成功则与 A 首批同时启 pr-review-miner；它可能比全部探索批次还久，正常 |
| Phase 2 收尾 | 两条 Track 全部完成才进用户门；任何 agent 超时先重跑再前进 |
| 记状态 | `module_statuses` 用 `{parent}/{submodule}` 键；专项单元键 `doc_scanner` / `git_workflow_scanner` / `pr_review_miner`（无平台则 skipped） |

产物：`phase2-profiles/{name}.json`、`phase2-docs.json`、`phase2-git-workflow.json`、`phase2-reviews.json`。批量规则与展示方式读 `references/phases.md § Phase 2`。

## Phase 3 模式合成

| IF `stack_mode` | THEN |
| --- | --- |
| single | 先定 guidelines 模式：探索单元总数 ≥8 → multi，否则 single，存 `guidelines_mode`；委派 pattern-synthesizer，输入=全部模块 profile + docs + git-workflow + reviews（如有）；single 出 `phase3-guidelines.md`，multi 出 `phase3-guidelines/` 目录 |
| multi | `guidelines_mode` 固定 multi。①串行：shared-synthesizer 吃全部 profile，出 `phase3-guidelines/shared.md`，先给用户审；②并行：每个 stack 一个 stack-synthesizer，只喂该栈 profile + shared.md + 栈元信息，出 `phase3-guidelines/{stack_name}/`；全部完成后逐栈给用户审 |

合成过程与质量检查读 `references/phases.md § Phase 3`。

## Phase 4 技能包生成

| IF | THEN |
| --- | --- |
| 起手 | 问用户生成哪些产出（默认全部） |
| 再问 | 是否接入 Codex MCP 对抗审查（默认 No；Yes 则生成 potion-adversarial-reviewer，经 MCP 调 OpenAI Codex 跨模型批评，需用户机器有 Codex CLI + ChatGPT/OPENAI_API_KEY，按次 opt-in） |
| 委派 | skill-writer，带 `adversarial_review: true|false`；细节读 `references/phases.md § Phase 4` |

## Phase 5 评估（可选但强烈建议）

1. 为每个技能/agent 建带 assertion 的 `evals.json`。
2. with/without-skill 对比执行，比产物质量。
3. description 触发测试：该触发的触发、不该触发的不触发。
4. 按 assertion 打分，失败迭代（最多 3 轮）。
5. 结果落 `phase5-workspace/` 与 `phase5-evaluation.json`。

用户选择跳过则 `phases.5.status = "skipped"`。完整流程读 `references/phases.md § Phase 5`。

## 交付

| IF `delivery_mode` | THEN |
| --- | --- |
| standalone（默认） | 装进 `.claude/` 自动发现；技能名带 `potion-` 前缀防冲突（/potion-ask、/potion-review 等） |
| review-only | 只展示全部生成文件，不安装不复制 |

standalone 安装步骤：

1. 扫冲突：`.claude/skills/potion-*`、`.claude/agents/potion-*`、`.claude/guidelines/` 或 `guidelines.md`。
2. 有冲突 → 四选项（备份到 `.claude/backup-{timestamp}/` 后装 / 覆盖 / 合并 guidelines / 取消）。
3. 复制：

```bash
mkdir -p {project_root}/.claude/skills {project_root}/.claude/agents
cp -r {workspace}/phase4-output/skills/potion-ask/ {project_root}/.claude/skills/potion-ask/
cp -r {workspace}/phase4-output/skills/potion-plan/ {project_root}/.claude/skills/potion-plan/
cp -r {workspace}/phase4-output/skills/potion-implement/ {project_root}/.claude/skills/potion-implement/
cp -r {workspace}/phase4-output/skills/potion-review/ {project_root}/.claude/skills/potion-review/
cp -r {workspace}/phase4-output/agents/ {project_root}/.claude/agents/
# guidelines 按模式：
cp {workspace}/phase4-output/guidelines.md {project_root}/.claude/guidelines.md      # single
cp -r {workspace}/phase4-output/guidelines/ {project_root}/.claude/guidelines/      # multi
```

4. 更新项目 AGENTS.md 引用生成的技能（流程读 `references/phases.md § Delivery`）。
5. 展示激活说明（/potion-ask 问代码库 / /potion-plan 先设计 / /potion-implement 按模式实现 / /potion-review 按标准审查）。

## 用户门（AskUserQuestion）

先展示摘要再提问；各门的问题与选项：

| 门 | 问题 | 选项 |
| --- | --- | --- |
| P1→2 | 模块拆分对吗？ | Looks good（进 P2）/ Needs changes（用户说拆分合并改名）/ Re-scan（换参重扫） |
| P2→3 | 探索发现要纠正吗？ | Looks good（进合成）/ Needs corrections（指出错漏）/ Re-explore modules（重探指定模块） |
| P3→4 | guidelines 怎么样？ | Looks good（生成技能包）/ Needs edits（指出改处）/ Regenerate（换侧重点重合成） |
| P4 对抗门 | 接入 Codex MCP 第二意见审查？ | No（推荐，标准包，以后可补）/ Yes（生成 potion-adversarial-reviewer，需 Codex CLI + key） |
| P4→5 | 技能包怎么继续？ | Run evaluation（推荐，先测）/ Install to .claude/（standalone）/ Package as plugin（可分发插件）/ Review files first（逐文件看） |
| P5→交付 | 评估完成，交付吗？ | Install / Iterate（修问题重跑失败项）/ Review first（先看评估细节） |

## Workspace 布局

```
.skill-gen-workspace/
├── state.json
├── phase1-module-map.json
├── phase2-profiles/{module|parent-sub}.json
├── phase2-docs.json / phase2-git-workflow.json / phase2-reviews.json
├── phase3-guidelines.md            # single-file
├── phase3-guidelines/              # multi-file：index/architecture/patterns/conventions/testing/pitfalls + module-notes/
│   └── （multi-stack：shared.md + {stack-name}/ 同构子目录）
├── phase4-output/
│   ├── guidelines.md（或 guidelines/）
│   ├── skills/{potion-ask,potion-plan,potion-implement,potion-review}/SKILL.md
│   ├── agents/{explorer,planner,implementer,reviewer}.md
│   ├── test-prompts.md / manifest.json
│   └── potion/                     # plugin 模式备选：.claude-plugin/plugin.json + skills/ + agents/ + guidelines + README
├── phase5-workspace/evals/{skill}-evals.json
│   └── iteration-{N}/{skill}/eval-{id}/{with_skill|without_skill}/output.md
└── phase5-evaluation.json
```

## Refresh 模式

| IF | THEN |
| --- | --- |
| 用户说 refresh skills / 更新技能包 / 重新分析，或检测到已完成 phases 的 workspace | 走增量刷新，不从零重生成 |
| 刷新流程 | ① git diff 或目录对比模块图找变更；② 只重探变更模块（选择性 Phase 2）；③ 新发现合并进现有 guidelines，保留 `<!-- user-edited -->` 段；④ 只重生成受影响技能，展示 diff 不贴全文；⑤ 只对变更技能跑评估 |

完整流程读 `references/phases.md § Refresh Mode`。

## 规模自适应（Phase 2 批量）

| 代码库规模 | 策略 |
| --- | --- |
| <100 文件 | 顺序全跑（通常 1-5 模块） |
| 100-500 | 并行全跑（3-15 模块，同一轮全启） |
| 500-2000 | 3-5 个一批，批间穿插早期合成 |
| 2000+ | 5-8 个一批，目录扫 6-8 层深 |
| 5000+ | 按重要性取 Top 30 深探其余略读；请用户排优先级；8-10 个一批 |

| IF | THEN |
| --- | --- |
| 已有 AGENTS.md / ARCHITECTURE.md | 先读，可短路发现阶段 |
| Monorepo | 每个 workspace 成员当独立模块 |
| agent 超时 | 缩小范围，请用户指出重点目录 |

## 输出格式

```text
【Phase】P1 / P2 / P3 / P4 / P5 当前状态
【产物】workspace 路径 + 交付路径
【验证】validate_output / 评估 / 触发测试结果
【未决】未过 assertion / 待用户确认项
```

## 示例

```text
[Input]
给一个 Flask 后端生成技能包。

[Output]
【Phase】P1 完成；P2 6 个模块；P3 guidelines；P4 4 skills + 4 agents；P5 8/10 pass
【产物】.skill-gen-workspace/phase1-module-map.json；phase3-guidelines/；phase4-output/；phase5-evaluation.json
【验证】validate_output.py 五个 Phase 通过；with/without 对比完成；触发 8 + 8
【未决】P5 2 条 assertion 未过，已迭代 1 轮
```

## 反模式

| IF | THEN |
| --- | --- |
| 跳过 Phase 1 直接生成技能 | 判不合格：没有模块图就没有边界 |
| 每个 Phase 不更新 `state.json` | 判不可续跑 |
| 预读整份 `references/phases.md` | 判上下文浪费：只读当前 § |
| 覆盖用户 `<!-- user-edited -->` 段 | 判破坏用户编辑 |
| 未评估且用户未明确跳过就安装 | 判交付未验证 |
| 把 module profile 当 guidelines | 判层级混淆 |

## 自检

- [ ] state.json 每阶段状态与时间戳已更新
- [ ] 每个门先摘要后提问（或用户明示跳门）
- [ ] 双 Track 全完成才过 P2 门
- [ ] guidelines 保留用户编辑段（refresh）
- [ ] 安装前已扫冲突
- [ ] AGENTS.md 已更新引用
- [ ] 评估失败迭代 ≤3 轮

## 依据（读取时机）

| IF 需要 | THEN 读 |
| --- | --- |
| 某 Phase 详细流程 / 交互脚本 / 错误处理 | `references/phases.md` 对应 § |
| agent 输入输出 JSON 契约 | `references/output-schemas.md` |
| 生成技能/agent 的起始模板 | `assets/templates/` |
| 阶段间产物校验 | 跑 `scripts/validate_output.py` |
