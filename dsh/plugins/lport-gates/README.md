# lport-gates — L-Port 0-LLM 确定性闸门 dsh 插件

> 权威副本 (asset of record)。开发与测试在 harness 工作区内进行
> (`/tmp/opencode/deepseek-harness` @ `b150a55` + paths 注册), 里程碑同步回本目录。
> 实施计划: `memory/plans/DSH_GATES_TS_PORT_PLAN.md`。

## P1-a 已交付

- `src/gate-core.ts` — slot_gate.py 忠实移植: 意图检测正则表 (9 组) /
  槽位表 / 6 个槽填充器 / 纯列举防御 / ::clarify 渲染器
- `src/index.ts` — G2 槽位门: `agent/pre-step` 拦截 → **enter + 注入澄清**
  (裸 reject 无文本通道, 见 memory/plans/DSH_P1_VERIFICATION_01_PRESTEP_REJECTION.md)
- `tests/lport-gates.spec.ts` — 9 用例全绿 (5 集成 + 4 平价)

## P1-b 已交付

- `src/condition-blocks.pipeline.generated.ts` — 从 pipeline_chat_system.md
  CONDITION 锚点提取的 10 个条件块 (生成件, 勿手改)
- `src/index.ts` G5 — 意图→条件块注入: 仅在携带新用户消息的 step 注入
  (工具续跑步自动去重); ir_confirm 豁免时注入特殊 IR 块替换标准块;
  always-inject (clarify/ir_confirm) + 意图触发集确定性排序
- 测试扩至 15 用例全绿 (新增 G5 集成 4 + buildConditionText 单测 2,
  P1-a 断言语义随双层设计更新)

## 运行测试 (须在 harness 工作区内)

```bash
cd /tmp/opencode/deepseek-harness
pnpm vitest run packages/guard/lport-gates   # 9 passed
pnpm exec tsc -b packages/guard/lport-gates  # 类型检查
```

## harness 工作区补丁清单 (clone 相对 b150a55)

- 新增 `packages/guard/lport-gates/` (本包)
- `tsconfig.base.json` paths 增加 `@deepseek-ai/dsh-lport-gates` → src 免构建解析

## P1-c 已交付

- G3 联网门: `tools/pre-execute` 否决式拦截 (deny+联网限制注记)。
  ⚠️ 表面不可见摘除不可行 — systemPrompt.tools() 注册为纯加法无减法语义
  [已验: core/system-prompt/src/index.ts:426-435], 故执行期否决为当前最优等价;
  条件快照随开关附注 [联网限制] 提示
- LAYER2 上下文契约强化: [LPORT-GATE-CONTEXT] JSON 支持尾随文本 (正则提取平衡花括号)
- 测试扩至 18 用例全绿 (G3 DENY/ALLOW 集成 2 + 附注单测 1)

## P1-d 已交付

- 关键未知项①实证通过: 插件可直写 AssistantMessage (session.append 无写入者
  限制; 事件 data 须 {turn,step,message} 包装) + enter([]) 零模型调用完成回合
- G1 参数列举短路: isPureParamListing 判定 + renderParamSheet 确定性渲染
  (gates.py:49-119 移植), creative 族 domain 门控, 渲染失败回落 LLM 路径
- 测试扩至 22 用例全绿 (G1 HIT/FALL×2/开关关闭)

## P1 收尾: G4 已交付

- detectQueryIntent (chat_service.py:684-720 十六正则移植) + Query 模式指引块
  (命中时随条件快照注入; 工具面收窄属宿主路由职责, 插件侧仅语义引导)
- 测试扩至 25 用例全绿 (G4 HIT/NEGATIVE/parity 对拍)

## ComfyUI MCP 接线 (方案2, 2026-08-25)

- `tests/comfyui-mcp.spec.ts` — li-client × comfyui-mcp (compact) 接线实证:
  元工具进模型可见面 + 往返走通 + 38 直连零泄漏; 决策文档见
  memory/plans/COMFYUI_MCP_INTEGRATION.md

## 待办 / 开放项

- G6/G7 后置校验: b150a55 无 assistant 文本后置钩子 [已验] — 待裁定:
  宿主/呈现层处理 or 上游 feature
- 多 domain 条件块资产 (creative/query) 按需扩展
- 直写 assistant 的 provenance 标识 (provider='lport-gates') 在 UI 层的呈现
  语义, 建议接入时与前端对齐
