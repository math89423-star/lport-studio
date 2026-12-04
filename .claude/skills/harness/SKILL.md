---
name: harness
description: 构建 harness（에이전트 팀 & 스킬 아키텍트）：为领域/项目定义专家 agent 并生成其技能。当用户说「하네스 구성해줘 / 하네스 구축해줘 / 하네스 설계 / 하네스 엔지니어링」、搭建 harness、设计 agent 团队、重构或扩展 harness，或说「하네스 점검 / 하네스 감사 / 하네스 현황 / 에이전트·스킬 동기화」等运维请求时使用。
---

# Harness（Agent 团队与技能架构师）

> 职责边界：本文件管「搭 harness」全流程——生成 `.claude/agents/` 定义与 `.claude/skills/` 技能、注册 AGENTS.md 指针、后续演化维护。单个技能怎么写细节归 `references/skill-writing-guide.md`；从代码库蒸馏技能包归 `potion-skill-generator`。

核心原则：

1. 产出 agent 定义（`.claude/agents/`）+ 技能（`.claude/skills/`）。
2. agent 团队是默认执行模式。
3. AGENTS.md 只登记 harness 指针（触发规则 + 变更历史），不放全量清单。
4. harness 是演化系统：每次执行后收反馈，持续更新 agent、技能与 AGENTS.md。

## 激活条件

| IF | THEN |
| --- | --- |
| 用户要新建/设计/重构 harness | 先走 Phase 0 审计，再按分支执行 |
| 用户要检查/审计/同步现有 harness | Phase 0 → Phase 7-5 运维工作流 |
| 只想生成一个技能文件 | 不用全流程，按 Phase 4 规则单做 |
| 要从代码库分析生成技能包 | 走 `potion-skill-generator` |

## 硬规则（IF → THEN）

| IF | THEN |
| --- | --- |
| 定义任何 agent | 必须落 `.claude/agents/{name}.md` 文件；禁止把角色只塞进 Agent 工具的 prompt |
| 用内置类型（general-purpose/Explore/Plan） | 仍要建定义文件；类型走 `subagent_type` 参数，文件写角色/原则/协议 |
| 调 Agent 工具 | 显式 `model: "opus"` |
| ≥2 个 agent 协作 | 默认 agent 团队（TeamCreate + SendMessage + TaskCreate 自协调）；只有「仅传结果、团队开销大于收益」才用子 agent |
| 团队模式含 QA | QA 用 `general-purpose`（Explore 只读跑不了验证脚本）；QA 核心是边界面交叉比对（API 响应 vs 前端 hook 同读对比 shape），且每模块完成即增量执行，不等全部完工 |
| 生成 `.claude/commands/` | 禁止：不生成任何 command |
| harness 完成 | AGENTS.md 登记指针（触发规则 + 变更历史），不放 agent/技能清单与目录结构 |
| 每次变更 | 记入 AGENTS.md 变更历史表（日期/内容/对象/原因） |

## Phase 0 现状审计（触发后第一步）

读 `.claude/agents/`、`.claude/skills/`、`AGENTS.md`，对照实际文件与记录找 drift，向用户汇报审计结果并确认执行计划。

| IF 现状 | THEN 分支 |
| --- | --- |
| agent/技能目录不存在或为空 | 新建：Phase 1 起全流程 |
| 已有 harness，要加 agent/技能 | 扩展：按下方选择矩阵只跑需要的 Phase |
| 要审计/修正/同步 | 运维：Phase 7-5 |

扩展时 Phase 选择矩阵：

| 变更类型 | P1 | P2 | P3 | P4 | P5 | P6 |
| --- | --- | --- | --- | --- | --- | --- |
| 加 agent | 跳过 | 只做 배치 决定 | 必做（含 3-0） | 需专用技能时（含 4-0） | 改 orchestrator | 必做 |
| 加/改技能 | 跳过 | 跳过 | 跳过 | 必做（含 4-0） | 连接变了才做 | 必做 |
| 架构变更 | 跳过 | 必做 | 只改受影响 agent（含 3-0） | 只改受影响技能（含 4-0） | 必做 | 必做 |

## Phase 1 领域分析

1. 从请求识别领域/项目。
2. 识别核心作业类型（生成/验证/编辑/分析）。
3. 基于 Phase 0 结果分析与现有 agent/技能的冲突与重复。
4. 探索代码库：技术栈、数据模型、主要模块。
5. 感知用户熟练度：按用词与提问水平调整沟通；对少编码经验的用户不裸用 assertion / JSON schema 这类术语。

## Phase 2 团队架构设计

执行模式选择：

| 模式 | IF 适用 | THEN 特征 |
| --- | --- | --- |
| agent 团队（默认） | ≥2 人协作、需实时协调/反馈交换/中间产物互引 | TeamCreate + SendMessage + TaskCreate 自协调 |
| 子 agent（备选） | 单体作业、只回结果即可、团队开销过大 | Agent 工具直调，`run_in_background` 并行 |
| 混合 | 各 Phase 特性明显不同（如并行收集→共识整合） | 按 Phase 混用，orchestrator 里逐 Phase 标注模式 |

架构模式（详见 `references/agent-design-patterns.md`）：流水线（顺序依赖）/ 扇出扇入（并行独立）/ 专家池（按况选调）/ 生成-验证 / 监督者（中央调度）/ 层级委派（递归）。

agent 拆分按专业性、并行性、上下文、复用性四轴判断；基准表见 `references/agent-design-patterns.md`。

## Phase 3 生成 agent 定义

| IF | THEN |
| --- | --- |
| 建新 agent 前 | 3-0：对照 `.claude/agents/` 查重，防同角色异名堆积；分类与复用设计见 `references/agent-design-patterns.md` |
| 写定义文件 | 必含：核心角色 / 作业原则 / 输入输出协议 / 错误处理 / 协作；团队模式加 `## 팀 통신 프로토콜`（收发消息对象与请求范围） |
| Phase 间需要不同专家组合 | 一队一时：先把前队产物落文件，解散旧队再建新队 |
| 含 QA agent | 按硬规则表 QA 三条执行；详见 `references/qa-agent-guide.md` |

模板与实例：`references/agent-design-patterns.md`（定义结构）+ `references/team-examples.md`（真实文件全文）。

## Phase 4 生成技能

技能落 `.claude/skills/{name}/SKILL.md`；写法细节读 `references/skill-writing-guide.md`。

| IF | THEN |
| --- | --- |
| 建新技能前 | 4-0：对照 `.claude/skills/` 查重；复用与泛化模式见 skill-writing-guide |
| 定结构 | SKILL.md 必须；可选 `scripts/`（重复确定性代码）、`references/`（按需加载）、`assets/`（输出用模板/图片） |
| 写 description | 它是唯一触发机制，写「积极（pushy）」：做什么 + 具体触发场景全列，并与形似但不该触发的情况区分 |
| 写正文 | 讲 Why 不堆 ALWAYS/NEVER；≤500 行；泛化不过拟合；命令式语气 |
| SKILL.md 逼近 500 行 | 细节拆 references/，正文留「何时读哪个文件」指针 |
| reference 文件 ≥300 行 | 顶部加目录（ToC） |
| 有领域/框架变体 | references/ 按领域分文件，只加载相关的 |
| 测试中发现 agent 反复写同一段脚本 | 预打包进 `scripts/` |
| 连接技能与 agent | 1 agent ↔ 1..N 技能，可共享；技能=怎么做，agent=谁来做 |

渐进披露三层：Metadata（name+description，常驻，~100 词）→ SKILL.md 正文（触发时，<500 行）→ references/（需要时，无上限）。

## Phase 5 整合与编排

orchestrator 是特殊技能：定义「谁在何时按什么顺序协作」。模板见 `references/orchestrator-template.md`。

| IF | THEN |
| --- | --- |
| 扩展现有 harness | 不新建 orchestrator，改现有的：团队构成/任务分配/数据流纳入新 agent，description 补新触发词 |
| 团队模式 | orchestrator 用 TeamCreate 建队、TaskCreate 派活；队员 SendMessage 自协调；leader 监控汇总、收尾解散 |
| 子 agent 模式 | Agent 直调，`run_in_background: true`，结果只回主 agent |
| 混合模式 | 每个 Phase 段首标注执行模式；常用组合：并行收集(子)→共识整合(队)、队生成→子验证、Phase 间解散重建队 |

数据传递协议：

| 策略 | 方式 | 适用 |
| --- | --- | --- |
| 消息 | SendMessage | 队：实时协调、轻状态 |
| 任务 | TaskCreate/TaskUpdate | 队：进度追踪、依赖管理 |
| 文件 | 约定路径读写 | 队+子：大数据、结构化产物、审计 |
| 返回值 | Agent 返回消息 | 子：结果收集 |

推荐组合：队=任务+文件+消息；子=返回值+文件。文件规则：中间产物进 `_workspace/`，命名 `{phase}_{agent}_{artifact}.{ext}`；最终产物才进用户指定路径，`_workspace/` 保留供审计。

| IF | THEN |
| --- | --- |
| 出错 | 重试 1 次，再失败就缺项继续并在报告注明；冲突数据不删，并列来源。详表见 orchestrator-template |
| 定团队规模 | 小（5-10 任务）2-3 人；中（10-20）3-5 人；大（20+）5-7 人；人均 3-6 任务；3 个专注队员优于 5 个涣散队员 |
| 登记 AGENTS.md | 只写：目标一行 + 触发规则（指向 orchestrator 技能）+ 变更历史表；不放 agent/技能清单、目录结构、执行细则 |
| 支持后续作业 | ① orchestrator description 含「다시 실행 / 재실행 / 업데이트 / 수정 / 보완 / 이전 결과 기반으로」等后续关键词；② Phase 1 加上下文确认：`_workspace/` 存在+部分修改→只重跑相关 agent；存在+新输入→旧 `_workspace/` 移 `_workspace_prev/` 后新跑；不存在→初跑；③ 每个 agent 定义写明「有旧产物时先读再改进、有反馈只改对应部分」 |

## Phase 6 验证与测试

方法论见 `references/skill-testing-guide.md`。

| IF | THEN |
| --- | --- |
| 结构验证 | agent 文件位置正确、frontmatter(name/description) 合法、agent 间引用一致、未生成 command |
| 团队模式 | 查通信路径、任务依赖、团队规模 |
| 子 agent 模式 | 查输入输出衔接、run_in_background、返回值收集 |
| 混合模式 | 查逐 Phase 模式标注、Phase 边界数据不断链（队产物接得上子输入） |
| 技能执行测试 | 每技能写 2-3 个真实口吻测试 prompt；可行时 with-skill / without-skill 并行对比；客观产物用 assertion，主观产物靠用户反馈 |
| 测试发现问题 | 反馈泛化后修技能（禁只对单例打补丁），改后重测，直到满意或无实质改进 |
| 触发验证 | should-trigger 8-10 条 + should-NOT-trigger 8-10 条；near-miss 要选边界模糊的（如「Excel 图表导出 PNG」测 xlsx vs 图像转换），不选明显无关的；同时查与现有技能的触发冲突 |
| 干跑 | Phase 顺序合理、数据链无死段、各 agent 输入匹配上游输出、错误回退路径可执行 |
| 收尾 | orchestrator 加 `## 테스트 시나리오`：正常流 1 条 + 错误流 ≥1 条 |

## Phase 7 演化与运维

| IF | THEN |
| --- | --- |
| 每次执行完 | 问一次反馈（结果要改进吗/团队与流程要改吗），不强求但必须给机会 |
| 收到反馈 | 按类型改对应对象：产物质量→该 agent 的技能；角色缺→agent 定义；顺序问题→orchestrator；团队构成→orchestrator+agent；触发漏→description |
| 任何变更 | 记 AGENTS.md 变更历史表 |
| 同类反馈 ≥2 次 / agent 反复失败 / 用户绕过 orchestrator 手动干活 | 主动提议演化，不等用户开口 |

运维工作流（Phase 0 判为运维时）：

1. 审计：agents/、skills/ 实际文件 vs orchestrator 配置，列不一致清单，汇报。
2. 渐进修改：按请求增/改/删，一次只改一处，改完立即做第 3 步。
3. 更新 AGENTS.md 变更历史。
4. 验证：结构验证（6-1）；影响触发则触发验证（6-4）；大改（架构变更或 ≥3 个 agent 增删）加执行测试（6-3）与干跑（6-5）；最后核对 AGENTS.md 与实际文件一致。

## 输出格式

harness 交付收口为：

```text
【审计】现状 / drift / 缺口
【产出】agents / skills / orchestrator / AGENTS.md 指针
【验证】结构 / 触发 / 干跑 / 执行测试
【未决】需用户确认的架构或范围
```

## 示例

```text
[Input]
为 L-Port 搭一个 3 人代码审查团队。

[Output]
【审计】现有 `.claude/skills` 4 个；无 `.claude/agents`；orchestrator 缺
【产出】`.claude/agents/reviewer.md` / `qa.md` / `orchestrator.md`；对应技能；AGENTS.md 指针
【验证】结构 6-1 通过；should/should-NOT 各 8 条；干跑 1 正常流 + 1 错误流
【未决】是否保留 `lport-review` 作为轻量入口
```

## 反模式

| IF | THEN |
| --- | --- |
| 只把角色写进 Agent prompt | 判不合格：必须落 `.claude/agents/{name}.md` |
| 生成 `.claude/commands/` | 判越权：不生成任何 command |
| 技能超 500 行不拆 | 判不合格：拆 references 并写读取时机 |
| description 只写能力不写触发 | 判触发失败 |
| 新建技能前不查重 | 判重复堆积 |
| AGENTS.md 放全量 agent/技能清单 | 判越界：只留指针 + 变更历史 |

## 交付自检

- [ ] `.claude/agents/` 定义文件齐全（内置类型也建文件）
- [ ] `.claude/skills/` 技能齐全（SKILL.md + references/）
- [ ] orchestrator 1 个（数据流 + 错误处理 + 测试场景）
- [ ] 执行模式已标注（混合则逐 Phase）
- [ ] 所有 Agent 调用带 `model: "opus"`
- [ ] 3-0 / 4-0 查重已做
- [ ] `.claude/commands/` 为空
- [ ] 与现有 agent/技能无冲突
- [ ] description pushy 且含后续关键词
- [ ] SKILL.md ≤500 行，超出已拆 references
- [ ] 2-3 个测试 prompt 执行验证完成
- [ ] should/should-NOT 触发验证完成
- [ ] AGENTS.md 指针 + 变更历史已登记
- [ ] orchestrator Phase 1 有上下文确认（初跑/后续/部分重跑）

## 依据（references 读取时机）

| IF 需要 | THEN 读 |
| --- | --- |
| 架构模式 / 拆分基准 / 定义模板 | `references/agent-design-patterns.md` |
| 真实 harness 实例全文 | `references/team-examples.md` |
| orchestrator 模板 / 错误策略表 | `references/orchestrator-template.md` |
| 技能写法 / 复用设计 / 数据 schema | `references/skill-writing-guide.md` |
| 测试与迭代方法论 | `references/skill-testing-guide.md` |
| QA agent 设计（边界面比对 / 7 个真实 bug 案例） | `references/qa-agent-guide.md` |
