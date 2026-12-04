---
name: lport-code
description: L-Port 项目代码编写。当用户要求添加、创建、实现、修改、写代码、修复 L-Port 的任何功能、端点、服务、插件、工具、命令时使用；即使未显式说「实现」，只要意图是在 L-Port 中产出代码即触发。
allowed-tools: Read, Write, Edit, Glob, Grep, Bash
model: inherit
effort: high
---

# L-Port 代码编写（lport-code）

> 职责边界：本文件管「在 L-Port 写代码」的全部纪律（自检清单 / 分层 / 工具 / 命令 / Full-Lite 双轨 / 测试）；审查已有代码归 `lport-review`；生成技能包归 `potion-skill-generator`。开工前必读 `AGENTS.md` 与 `ARCHITECTURE.md`（L-Port 架构 DNA）。

## 激活条件

| IF | THEN |
| --- | --- |
| 用户要在 L-Port 新增/修改功能、端点、服务、插件、工具、命令 | 按本文件执行 |
| 用户要审查/review 已有代码 | 走 `lport-review` |
| 要生成/刷新整套技能包 | 走 `potion-skill-generator` |
| 动手前 | 先读 `AGENTS.md` 与 `ARCHITECTURE.md` |

## 硬规则（IF → THEN）

| IF | THEN |
| --- | --- |
| 写任何新代码 | 过下方 7 条自检，每条违反 = 技术债 |
| 写函数签名 | 完整类型注解：`dict[str, Any]` 而非裸 `dict`，`list[dict[str, Any]]` 而非裸 `list` |
| 写 API 路由 | ≤8 行，只做 parse→delegate→return；ORM 操作放 Service 层 |
| 写异常处理 | 禁 `except Exception: pass`；所有异常至少 `logger.warning(..., exc_info=True)` |
| 出现数字字面量 | 提取为模块级常量或从 Config 读取 |
| 嵌套超过 3 层 | 提取函数 |
| 想改数据表结构 / 新增 API 端点 / 改 schema 字段语义 | 停手：架构师裁定，不自行做 |
| 想顺手优化任务范围外的代码 | 禁止（§0） |
| 要写角色/画师/标签名 | 必须工具查证，禁凭记忆编造 |
| 调工具 | 按 curated → full → web 顺序，不可跳级、不可逆 |

## 新代码自检清单（7 条）

1. [ ] 单一职责：模块只有一个职责，不往现有大文件塞不相关函数
2. [ ] 类型注解：所有函数签名完整
3. [ ] API 路由 ≤8 行：parse→delegate→return
4. [ ] 无反向依赖：services/ 不 import api/ 层
5. [ ] 嵌套 ≤3 层
6. [ ] 无裸异常
7. [ ] 无魔法数字

## 分层约束

| 层 | 规则 |
| --- | --- |
| `api/` | 薄层 ≤8 行；禁直接 db.session、禁业务逻辑 |
| `services/` | 业务逻辑唯一归属；可调 domain + infrastructure；禁 import api/ |
| `domain/` | 纯实体，零外部依赖；禁引用 infrastructure/models/services |
| `plugins/` | 继承 `PluginBase`，必须实现 5 个方法：`metadata` + `get_input_schema` + `get_output_schema` + `get_parameter_config` + `async execute` |
| `infrastructure/` | 持久化/缓存/HTTP/插件加载，通过 DI 容器注入 |

## 工具体系（新工具接入 7 条）

| IF | THEN |
| --- | --- |
| 写工具描述 | ≥3 句：what / when / when NOT / params / limits |
| 写返回 | 格式 `{query, candidates, found, source}`，经 `_adapter_utils.py` 包装 |
| 处理异常 | 走 `safe_call()` → `found=false`，禁裸异常传播 |
| 定义 schema | `strict=True` + `additionalProperties: false` |
| 延迟初始化模块级缓存 | 加 `threading.Lock` 双检锁 |
| 注册工具 | 进正确的 `*_TOOLS` 列表（PIPELINE / CREATIVE / QUERY） |
| 面向 8B 暴露工具 | 总数 ≤10（§B-4） |

工具分类注册：

| 工具类型 | 注册到 |
| --- | --- |
| 查库类（标签/角色/画师） | 三个工具集都加 |
| Web / Canvas / History / Template | 仅 PIPELINE + CREATIVE |
| 管线专用 | 仅 PIPELINE |
| 任何修改状态 / 发起网络请求 / 访问画布的工具 | 禁入 `QUERY_CHAT_TOOLS`（§B-4） |

## 命令系统

IF 新增 `/xxx` 命令 THEN 三处同步注册，缺任一 = 未完成接入：

1. `CommandInput.vue` — `COMMANDS[]` 追加条目
2. `ChatWorkspace.vue` — `sendMessage()` 拦截或放行
3. `pipeline_chat_service.py` — `_COMMAND_PREFIXES` 防御性映射

路由优先级：前端拦截 > 后端 `_COMMAND_PREFIXES` > LLM 对话。

## Full/Lite 双轨

| IF | THEN |
| --- | --- |
| 维护提示词文件 | 6 个 `.md` 独立维护：Full ×3（pipeline/creative/query）+ Lite ×3（pipeline_lite/creative_lite/query_lite）（§C-1） |
| 理解两轨关系 | Full 和 Lite 是平级角色（宪法第二/三条），Lite 不是 Full 的降级派生 |
| 改共享宪法规则（防编造/意图分类/级联/执行边界） | 同步检查两轨（§C-2） |
| 写 Lite 文件 | 独立设计 8B 特化纪律，不照搬 Full：硬祈使句 + 禁止编造 + 禁止重复调用 + ACT FIRST + 短句 + 禁并行（§B-3） |
| 写 Full 文件 | 含并行调用 + 错误恢复 + Token 效率 + 软祈使（§B-2） |
| 新增占位符 | 同步更新 `_DOMAIN_PLACEHOLDERS` 白名单（§C-3） |

## Skill 写法

| IF | THEN |
| --- | --- |
| 新建 Skill 文件 | frontmatter 含 name + description（description 写触发条件）；version 等元信息移正文 |
| 定职责 | 单一职责，一个 Skill 只做一个能力 |
| 写激活条件 | 显式定义（IF→THEN 表） |
| 写正文 | 不重复 system prompt 中的通用纪律（防编造铁律、工具路由、分类决策树） |
| 交付 | 在 `tests/promptfoo/` 下有测试用例 |

## 测试要求

| IF | THEN |
| --- | --- |
| 新插件 | 必须含 `test_plugin_io_parity.py` |
| 新工具 | 测试覆盖 found=true + found=false 两条路径 |
| 配测试 DB | `conftest.py` 强制 `DEPLOYMENT_MODE=desktop` + temp SQLite |
| 测试连 instance/ 真实数据库 | 禁止：[DB-GUARD] 围栏 |

## 输出格式

代码改动收口为：

```text
【改动】文件:行号 + 一句话
【契约】接口 / 数据 / 分层影响
【验证】实际跑过的命令与结果
【风险】未覆盖项 / 需架构师裁定项
【未决】无则写无
```

## 示例

```text
[Input]
给 `/api/v1/characters` 增加 `GET /<id>/shots` 子资源。

[Output]
【改动】api/character_routes.py:42 新增薄路由；services/character_service.py:88 组子资源
【契约】GET /api/v1/characters/<id>/shots → {code:0,data:[...]}；404 信封不变
【验证】pytest tests/test_character_api.py -q → 6 passed
【风险】shots 表未建索引，分页可能慢；不在本次改
【未决】无
```

## 反模式

| IF | THEN |
| --- | --- |
| 只写代码不跑测试 | 不合格：补最小验证 |
| 任务外顺手重构 | 拆成单独改动 |
| API 路由里直接 `db.session` | 判分层违规 |
| 新端点不更新 schema / 测试 | 判未完成接入 |
| 凭记忆写角色/画师/标签 | 先查工具，否则判编造 |

## 自检

- [ ] 已读 `AGENTS.md` 与 `ARCHITECTURE.md`
- [ ] 7 条新代码清单全过
- [ ] 分层无违规
- [ ] 工具/命令注册齐全
- [ ] Full/Lite 两轨同步
- [ ] 测试隔离达标
- [ ] 未越权改表结构/端点/schema
