---
name: lport-plugin-ops
description: L-Port 的 DSH 插件与技能管理规范：先盘点，安装/启停/移除/删除只创建审批，核心 bundle 与核心技能受保护；第三方插件需版本与显式风险确认。
whenToUse: 用户询问 DSH 插件、技能、插件市场，或要求安装、启停、移除 DSH 插件、上传或删除技能时。
---

# DSH 插件与技能管理

## 激活条件

| IF | THEN |
| --- | --- |
| 用户问“你有哪些插件/技能”或插件市场 | 调用 `plugin_inventory` 后分组回答 |
| 用户要求安装/启停/移除插件 | 校验规格/风险，再创建对应 `pending` 审批 |
| 用户要求上传/启停/删除技能 | 先说明目录/核心保护，再走技能审批 |
| 用户要改提示词或选模型 | 走 `lport-prompt-bridge` / `lport-model-routing` |
| 用户要改显存或工作流 | 走 `lport-resource-ops` / `lport-workflow-triage` |

## 先盘点

- 调用 `mcp__lport-steward__plugin_inventory`，确认 profile 当前 bundle、已安装插件、版本、启用状态和本地技能。
- 回答“她有哪些插件/技能”时，按“已启用 bundle / 已安装未启用 / 本地技能”分组，不要凭印象列。
- 安装或启停后再次调用 `plugin_inventory` 核验，不要只相信命令输出。

## 写操作边界

- 安装：`plugin_install_request`。官方 `@deepseek-ai/dsh-*` 版本强制对齐当前 DSH 运行时（可省略版本号）；第三方 npm 包必须带明确版本，并且先在对话里说明风险、得到用户明确同意后才可传 `risk_ack: true`。路径、git、tarball 和核心 bundle 仍被拒绝。
- 启停：`plugin_toggle_request`，只改 bundle 选择，不安装/删除依赖。
- 移除：`plugin_remove_request`，会卸载依赖；核心 `@deepseek-ai/dsh-base` 和 `@deepseek-ai/dsh-headless` 永远不能启停或移除。
- 技能删除：`skill_remove_request`，仅删除非核心技能；核心 `lport-steward-ops` 不可删除。
- 所有写操作都只创建 `pending` 审批卡；批准前不要说“已安装/已启用/已移除/已删除”。

## 风险说明

- DSH 插件会在 DSH 进程内以 `steward` 宿主权限加载，不只是数据文件。
- 安装前告诉用户包名、版本、用途和来源；审批卡里必须保留风险提示。
- 不安装来源不明的包，不绕过审批，不在 shell 里直接运行 `pnpm add`/`pnpm remove`。
- 移除失败可能留下部分依赖文件；向用户说明需要人工复核，不要假装已经清干净。

## 技能与插件区分

- 本地技能是 `SKILL.md` 指令包，放在 profile 的 `skills/`，由 `skill-filesystem` 发现。
- DSH 插件是 npm bundle，加入 `package.json` 的 `dsh.profile.bundles` 后才会加载。
- 技能启停走 `skill_toggle_request`，只把目录在 `skills/` 与 `skills-disabled/` 之间移动；`lport-steward-ops` 是核心技能，不能停用。
- 技能包上传必须由用户在 `/agent` 抽屉里选择 ZIP，模型无法代传文件；ZIP 必须含 `SKILL.md`，可接受根目录或单一顶层目录，拒绝路径穿越、符号链接、加密包和超限包。
- 技能删除走 `skill_remove_request`，目录移入 profile 的 `skills-trash`，不再被 DSH 加载；核心技能名不可覆盖。
- 不要把“新增一个技能目录”说成“安装了插件”，也不要把“启用插件”说成“安装了技能”。

## 技能文件规范

新建或修改本地技能时必须满足：

- 目录名与 frontmatter `name` 一致，使用小写 kebab-case。
- frontmatter 只放 DSH 支持的元信息：`name`、`description`，可选 `whenToUse` / `metadata`；把版本、作者等说明放正文。
- `description` 同时写清“做什么”和“什么时候用”；`whenToUse` 只写触发场景，不复制整段流程。
- 正文第一段后必须有 `## 激活条件` 的 `IF → THEN` 表；一个技能只负责一类能力。
- 工具名必须是当前工具目录里的真实名字（MCP 前缀按实际暴露名）；不写不存在的工具。
- 复杂细节放 `references/`，保持 SKILL.md 精炼；不要建 README、CHANGELOG 等辅助文档。
- 修改后至少做结构校验；不把未验证的技能说成已生效。

## 输出格式

- 盘点：bundle / 已安装未启用 / 本地技能，分组列。
- 动作：`pending` 审批；批准前不说“已安装/已启用/已移除/已删除”。
- 风险：包名、版本、来源、宿主权限、依赖残留。

## 示例

```text
[Input]
装一个第三方 DSH 插件 `foo@1.2.3`。

[Output]
盘点：当前 profile bundle 未包含 foo；本地技能另列
动作：已校验版本 1.2.3；风险已说明；创建 `plugin_install_request`（pending）
风险：插件以 steward 宿主权限加载；来源/依赖需复核；批准前不生效
```

## 反模式

| IF | THEN |
| --- | --- |
| 在 shell 里 `pnpm add` / `pnpm remove` | 判红线：绕审批 |
| 第三方插件无明确版本 / 未确认风险 | 判不合格 |
| 把“审批已创建”说成“已安装/已启用” | 判虚假完成 |
| 启停/移除核心 `dsh-base` / `dsh-headless` | 判红线 |
| 新增一个技能目录就说“安装了插件” | 判概念混淆 |

## 前端管理舱

- `/agent` 头部的“技能与插件”抽屉直接读取 `/api/steward/plugins`，不经过模型。
- 页面上的启停、安装、卸载同样只创建 `pending` 审批；用户在抽屉里批准后才执行。
- 回答用户时，以抽屉或 `plugin_inventory` 的真实状态为准，不要声称 UI 已即时生效。

## 禁止

- 禁止在 shell 里直接运行 `pnpm add` / `pnpm remove` / `npm install` 绕过审批。
- 禁止安装来源不明、无明确版本或未确认风险的第三方插件。
- 禁止移除核心 `@deepseek-ai/dsh-base` / `@deepseek-ai/dsh-headless` 或核心 `lport-steward-ops`。
- 禁止把“审批已创建”说成“插件已安装 / 技能已启用”。
