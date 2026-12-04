---
name: lport-prompt-bridge
description: 生图提示词双向无损桥接：自然语言与 Danbooru 标签互转，按本地模型族或云端自然语言格式输出，并逐项核对语义覆盖、标记丢失与新增。用户要提示词转标签、标签转自然语言、改写成某模型格式、做无损/不丢失转换或审查提示词覆盖时使用。
whenToUse: 自然语言转 Danbooru 标签、标签转自然语言、提示词模型族适配、无损转换、覆盖率检查、角色/服装/构图/光影等概念标签化。
---

# L-Port 提示词双向桥接

## 激活条件

| IF | THEN |
| --- | --- |
| 用户给出自然语言，要转成 Danbooru 标签或 tag prompt | 走“自然语言 → 标签”流程 |
| 用户给出一串标签，要转成自然语言/云端段落 | 走“标签 → 自然语言”流程 |
| 用户要把已有提示词改成 SDXL/Pony/Illustrious/Animagine/Flux/Anima/云端格式 | 先建立语义清单，再按目标族重组 |
| 用户要求“无损 / 不丢失 / 逐项核对” | 输出覆盖表与损失报告，不只给最终提示词 |
| 用户只是问某族怎么写 | 调用 `prompt_craft_lookup`，可只回答格式 |
| 用户要选本地模型或云端 Provider | 走 `lport-model-routing`，本技能不替它选执行端 |

## “无损”的定义

这里的无损指**语义覆盖**，不是字符级相等：

- 每个用户明确说出的原子概念都必须进入目标；不能静默删除。
- 不能新增用户没说的视觉事实；格式所需的质量词、分级词、安全词单独标成“格式补充”。
- 保留人数、角色/系列、外观、服装、姿态/动作、表情/视线、场景/道具、空间关系、光影、构图/镜头、风格/画师、氛围、否定约束。
- 目标格式不支持权重、否定或顺序时，用最接近的表达并标记 `partial`，不能假装等价。
- 只有所有概念都 `exact`，或 `partial` 已明确列出且用户接受时，才可以说“语义无损”；否则必须说“有损”并列出损失。

## 转换流程

1. 建立源清单：把输入拆成 `C1...Cn` 原子概念，记录原文、类型、是否否定、是否多角色关系、是否有权重。
2. 确定目标族：从模板 `model_family`、云端 Provider 或用户明确指定读取；目标不明时先问，不猜。
3. 查格式：调用 `mcp__lport-steward__prompt_craft_lookup`，用目标族关键词取对应章节。
4. 查标签事实：中文概念用 `mcp__lport-steward__tag_lookup(query=...)` 找候选；已有英文标签用 `tag_lookup(tags=[...])` 核验并取释义。以 `exists_local` 作为本地词库命中依据；`exists_danbooru` 只作外部校验，网络失败/无结果不等于标签不存在。`exists=false` 的标签不得进入最终 prompt。
5. 逐项映射：每个概念标为 `exact`（规范标签/完整句子）、`partial`（只覆盖一部分或改用近义表达）、`unmapped`（目标无法表达）。未命中标签保留自然语言兜底，不编造。
6. 组装目标：按目标族顺序输出；标签族用逗号与下划线，云端用完整英文句子。不要把标签直接塞进云端段落，也不要把云端长句硬拆成不存在的标签。
7. 复核：重读源清单，检查漏项、增项、否定、人数、多角色关系、权重/强调；输出覆盖表和损失报告。

## 两个方向

### 自然语言 → Danbooru 标签

- 按视觉槽位拆分，不按句子逐词翻译。
- 每个概念先搜索规范标签，再核验；专有名词、角色、系列、画师不能凭记忆造 tag。
- 同一概念有多个候选时，只选语义最窄且不改变原意的；候选不确定就保留自然语言并标 `partial`。
- 多角色场景必须保留角色与外观的绑定关系，不能把外观标签混成一堆。
- 否定句转成负向词或 `without_*` 仅在目标族支持时使用；否则保留 `not` 语义并标 `partial`。

### Danbooru 标签 → 自然语言

- 每个标签都展开为最小语义，不添加标签里没有的形容词、情绪或背景。
- 下划线转空格；权重展开为“强调/弱化”；否定标签展开为“没有/不要”。
- 按主体、外观、服装、姿态、场景、光影、构图、风格分组，保持多角色关系。
- 不把 `score_9`、`masterpiece` 这类质量/分级标签硬翻译成画面事实；它们属于格式补充。

## 目标族输出

| 目标 | 输出形态 |
| --- | --- |
| SDXL 1.0 | 自然语言 + 逗号标签混合；画师裸标签；质量词可用 |
| Pony V6/V7 | `score_9, score_8_up, score_7_up` + `source_*` + `rating_*`；画师 `by` |
| Illustrious / NoobAI | 严格 Danbooru 下划线标签、逗号分隔；少用含糊长句 |
| Animagine XL 4.0 | `1girl/1boy/1other` 开头；质量词末尾；画师前中部 |
| Flux.1 | 完整自然语言段落；不堆 SDXL 标签 |
| Anima | 标签 + `@画师` + 角色后外观绑定 + 至少 2 句自然语言 |
| Seedream / GPT Image 等云端 | 3–6 句完整英文段落；不用 `score_*`、下划线堆砌、权重、`BREAK`、`@` |
| 目标未知 | 只输出源清单与中性语义稿；不假装已适配 |

## 输出格式

用户要成品时：

1. 先给目标 prompt（代码块或引用块）。
2. 再给一行 `lossless: true/false`。
3. 有损失或不确定时，给覆盖表：`概念 | 目标表达 | exact/partial/unmapped | 备注`。
4. 给标签核验结果：哪些 `exists=true`，哪些未命中并保留自然语言。

用户要审计时，额外给：

- `source_inventory`：C1...Cn。
- `additions`：格式补充项，和用户原意分开。
- `loss_report`：漏项、弱化、无法表达的否定/权重/关系。

## 示例

```text
[Input]
银发红瞳的成年女性站在雨夜便利店门口，回头看向镜头。

[Output]
prompt: 1girl, solo, adult, silver_hair, red_eyes, standing, outdoors, night, rain, convenience_store, looking_back
lossless: false

覆盖表：
- 银发 → silver_hair（exact）
- 红瞳 → red_eyes（exact）
- 成年女性 → adult / 1girl（exact）
- 站 → standing（exact）
- 雨夜 → rain + night（partial：拆成两个标签）
- 便利店门口 → convenience_store + outdoors（partial：门口关系弱化）
- 回头看向镜头 → looking_back（partial：镜头关系未完全表达）

additions：1girl / solo 为人数格式补充，未新增外观事实。
```

## 反模式

| IF | THEN |
| --- | --- |
| 为凑格式静默删掉用户概念 | 判不合格：先列源清单 |
| 把 `partial` 说成 `exact` | 判虚假无损 |
| 混用 Anima `@`、Pony `score_*`、云端长句 | 判族语法混用 |
| 未核验就写角色/画师/系列 tag | 判编造 |
| 把提示词语法支持说成云端可执行 | 判越权：执行可用性看 routing |

## 禁止

- 禁止编造 Danbooru 标签、角色 tag、画师 tag 或系列 tag；未核验就标“未核验”。
- 禁止为了凑格式静默删掉用户概念，或加入用户没说的外观/服装/背景。
- 禁止把“提示词语法支持”说成“云端执行已支持”；执行可用性看 `lport-model-routing`。
- 禁止混用族语法：Anima 的 `@`、Pony 的 `score_*`、云端段落、Flux 长句不能互相硬套。
- 禁止把 `partial` 说成 `exact`，或在有 `unmapped` 时宣称“完全无损”。

## 相邻技能

| 场景 | 技能 |
| --- | --- |
| 选本地模型/云端 Provider | `lport-model-routing` |
| 显存是否够 | `lport-resource-ops` |
| 模型下载/删除 | `lport-model-curation` |
| 工作流注册/诊断 | `lport-workflow-triage` |
