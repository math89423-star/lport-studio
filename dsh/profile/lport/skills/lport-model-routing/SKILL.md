---
name: lport-model-routing
description: L-Port 生图模型与云端 Provider 的路由规范：区分本地 SDXL 衍生族、Flux、Anima 与云端 gpt_image、flux、novelai 的真实可执行性，处理显存门槛、未实装 Provider 和本地/云端切换。用户问用哪个模型、云端 API 能不能用、为什么云端失败、该本地还是云端时使用。
whenToUse: 模型族选择、本地/云端取舍、云端 Provider 状态、模型兼容性、LoRA/模板族匹配、云端失败定位、API 是否已接入。
---

# L-Port 生图模型与云端路由

## 激活条件

| IF | THEN |
| --- | --- |
| 用户问“用哪个模型 / 哪个族 / 本地还是云端” | 按本技能做路由，先盘点再推荐 |
| 用户问某个云端 API 能不能用、为什么失败 | 调用 `cloud_engine_status`，区分“配置存在”和“代码可执行” |
| 用户问 LoRA、模板、模型族是否兼容 | 先看 `model_family` 和模板元数据，不按文件名猜 |
| 用户问显存是否够、OOM、能开几个 | 走 `lport-resource-ops` |
| 用户要下载/删除模型 | 走 `lport-model-curation` |
| 用户要改写提示词格式 | 走 `lport-prompt-bridge` |

## 本地模型族

先调用 `mcp__lport-steward__model_inventory` 看已缓存资产，再用 `mcp__lport-steward__workflow_list` 看模板的 `model_family`、`min_vram_mb`、`engine_scope`。

| 族 | 提示词/兼容要点 | 选型注意 |
| --- | --- | --- |
| SDXL 1.0 | 自然语言 + Danbooru 标签混合，逗号分隔，CLIP Skip 1 | SDXL LoRA 只配 SDXL 系 |
| Pony V6/V7 | `score_9, score_8_up, score_7_up`、`source_*`、`rating_*`、`by 画师`，CLIP Skip 2 | V6+ 对画师名支持有限，别把旧经验硬套 |
| Illustrious / NoobAI | 严格 Danbooru 下划线标签，质量词，CLIP Skip 2 | 标签敏感，少用含糊自然语言 |
| Animagine XL 4.0 | `1girl/1boy/1other` 开头，质量词末尾，画师放前中部 | 质量词位置不能照 SDXL 抄 |
| Flux.1 | 自然语言段落为主，不兼容 SDXL 标签堆砌 | 不要拿 SDXL LoRA 直接套 Flux |
| Anima | Qwen3 文本编码器，`@画师`、角色后紧接外观绑定、自然语言 ≥2 句 | 画师和外观绑定缺失会明显漂移 |
| NovelAI | 云端族，标签/自然语言混合 | 执行侧按 `novelai` Provider 判断 |

约束：

- 不要只凭 checkpoint 文件名判断架构；优先用模板 `model_family`、资产元数据或工作流扫描结果。
- 模板族展开只代表模板结构可复用，**LoRA 资产不能跨族互换**。
- 本地模板的 `min_vram_mb` 是门槛不是保证；实际容量结论交给 `lport-resource-ops`。
- 提示词格式由 `lport-prompt-bridge` 统一处理；选型时不要同时改写提示词。

## 云端执行现状

先调用 `mcp__lport-steward__cloud_engine_status` 取证。当前代码链路只有以下 Provider 可执行：

| Provider | 当前状态 | 说明 |
| --- | --- | --- |
| `gpt_image` | 可执行（需激活配置） | OpenAI / VectorEngine 兼容图像接口 |
| `flux` | 可执行（需激活配置） | Replicate Flux |
| `novelai` | 可执行（需激活配置） | NovelAI 图像接口 |
| `gemini` | 未实现 | 配置存在也不等于可执行 |
| `tsubaki` | 占位 | `spec_pending`，零发送，不扣费 |
| `seedream` | 仅提示词语法 | 当前没有专用执行 Provider，别声称已接入 |
| `nano_banana` | 仅提示词语法 | Gemini 系执行未接入 |
| `cloudmodel` | 提示词伞名 | 不是可执行 Provider |

路由规则：

- 用户点名 Provider 时，该 Provider 必须有**激活配置**；没有就明确说“未配置/未激活”，不要静默换到别的 Provider。
- 用户没有点名时，不要替用户假设默认 Provider；先展示 `active_provider`，再确认。
- `executable=true` 只代表代码链路和激活状态；不代表额度充足、单价、内容审核或输出质量。
- 额度探测是只读的；没有返回额度时就说“不可查”，不要编造余额。
- 云端会接收提示词和参考图；涉及隐私或未公开素材时先提醒用户。

## 路由决策

| 条件 | 选择 |
| --- | --- |
| 本地族匹配、显存预算通过、队列空闲、数据需留在本地 | 本地 ComfyUI |
| 本地显存不足/OOM、云端 Provider 可执行且用户接受数据出站 | 云端 |
| 本地族匹配但 LoRA/模板不兼容 | 换匹配族或换模板，不硬套 |
| 云端 Provider 未实现/未激活 | 不执行；给配置或本地替代方案 |
| 只问提示词格式 | 不选模型，交给 `lport-prompt-bridge` |
| 只问模型文件是否存在 | 用 `model_inventory` / `model_files`，不要启动生成 |

## 输出格式

- 推荐：本地族或云端 Provider，一句话理由。
- 证据：模型/模板 `model_family`、`min_vram_mb`、Provider 激活/可执行状态。
- 风险：显存、LoRA 不兼容、数据出站、额度/单价未知、Provider 未实装。
- 不把“配置存在”“提示词支持”“代码可执行”混为一谈。

## 示例

```text
[Input]
我想用 Seedream 在云端直接出图，能跑吗？

[Output]
推荐：不能作为云端执行 Provider；只能按 Seedream 提示词语法处理
证据：`cloud_engine_status` 无专用 Seedream Provider；`executable=false`
风险：不要把“提示词支持”说成“已接入”
下一步：用本地可执行族，或 `gpt_image` / `flux` / `novelai`（需激活且用户接受数据出站）
```

## 反模式

| IF | THEN |
| --- | --- |
| 配置存在就判“可执行” | 判混淆：要看代码链路与激活状态 |
| 提示词语法支持就判“已接入” | 判夸大：执行侧可能没有 Provider |
| Provider 未激活时静默换到别家 | 判越权：先说明并让用户选 |
| 没返回额度却编造余额/单价 | 判编造 |
| 不确认数据出站就把本地请求切云端 | 判越权 |

## 禁止

- 禁止编造云端 Provider、模型名、额度、单价或“已接入”。
- 禁止把 `min_vram_mb` 当成实测峰值，或承诺一定不 OOM。
- 禁止在用户不知情时把本地请求切到云端，或把云端请求切到本地。
- 禁止用 shell 改 Provider 配置或读取 API Key；配置变更走设置页/审批边界。

## 相邻技能

| 场景 | 技能 |
| --- | --- |
| 显存/内存/队列容量 | `lport-resource-ops` |
| 模型搜索、下载、删除 | `lport-model-curation` |
| 提示词格式与双向转换 | `lport-prompt-bridge` |
| 工作流注册/诊断 | `lport-workflow-triage` |
