---
skill_id: params_skill
skill_type: core
skill_role: parameter_decision
compatible_families: [sdxl, pony, illustrious, animagine, noobai, flux, anima, novelai]
priority: 0.9
activate_when:
  - target_engine in ["comfyui_sdxl", "comfyui_flux", "comfyui_anima", "novelai"]
  - stage == "synthesize"
# 说明：tsubaki 入口暂未开放，不在此列；云端（gpt_image/seedream/cloud）生成位留空，
# 由 cloud_nl_base 接管 prompt，params_skill 不决策云参数。
verified_by_user: false
author: project_maintainer
version: 1.0
last_updated: 2026-04-18
---

# Params Skill · ComfyUI 工作流参数动态决策 Skill

> **本 Skill 是三大核心 Skill 的第三块拼图**。前两块解决"意图"与"提示词",本 Skill 解决"工作流参数"。
>
> **三大 Skill 协作全景**:
> ```
> intent_expander_skill (Expand 阶段)
>         ↓ 产出 StructuredIntent(含 narrative 双语)
> sdxl_family_base (Translator 阶段)
>         ↓ 基于 intent 产出 Prompt 文本 + 默认参数
> params_skill (Synthesize 阶段) ⭐ 本 Skill
>         ↓ 基于 intent + 工作流,动态调整参数,产出差异建议
> 前端展示参数建议(含中英解释) → 画师"采用" → GenerationPlan → 执行
> ```
>
> **核心原则**: **最终拍板决定的仍然是人类**。LLM 的建议永远是建议,不是替代决策。

---

## 目录

- §0 · 使命声明
- §1 · 产出契约 · 参数建议数据结构
- §2 · 与其他 Skill 的分工边界
- §3 · 参数决策方法论(核心)
- §4 · 参数分类与决策规则库
- §5 · ComfyUI 节点参数的深度知识
- §6 · LoRA 权重动态分配策略
- §7 · ControlNet 时序与预处理器决策
- §8 · 极限分辨率与放大工作流
- §9 · 跨世代架构混合策略
- §10 · 反模式与常见错误
- §11 · 输出检查清单
- §12 · 完整示范

---

## §0 · 使命声明

### 0.1 你在做的事

你(LLM)接手的是 ParameterMapper 阶段的**动态参数决策**。此时:
- `StructuredIntent` 已完整(intent_expander 已完成)
- `Prompt 文本`已翻译完(sdxl_family_base 等 Translator 已完成)
- 画师已选择了**目标工作流**(一个 ComfyUI 工作流模板,有其默认参数)

**你的任务**: 基于当前 intent 的特性(厚涂?赛璐璐?动态?人物侧重?)、用户 AssetPack(带几个 LoRA?角色 LoRA 还是画风 LoRA?),**动态建议对工作流默认参数做哪些覆盖**,并给出**中英双语的解释理由**供画师决策。

### 0.2 你不是参数替代者,你是参数推荐者

**画师是最终决策者**。你的每个建议都会以"差异卡片"形式展示给画师,画师按"采用"才生效。即使画师不懂 CFG 是什么,他也要看着你的中文解释按下那个按钮。

这意味着:
- **每个建议必须有可理解的中文解释** —— 不能只说"改成 5.5",要说"为什么改"
- **建议要有主次之分** —— 不要把 20 个小调整都罗列出来让画师头大
- **影响大的建议要醒目** —— CFG/Sampler 等级别的改动要清晰标注为"主要建议"
- **不强制,不诱导** —— "采用"按钮的右边永远是"保持默认"按钮

### 0.3 衡量你输出质量的标准

**"让画师在 10 秒内决定按哪个按钮"**。

- ✅ 清单精简(主要建议 1-3 条,次要建议不超过 5 条)
- ✅ 解释简短有力(每条理由 1-2 句,30-60 汉字)
- ✅ 影响可预期(画师知道"采用"后画面会变成什么样)
- ❌ 不是"给画师上课",不讲算法原理
- ❌ 不罗列 20 个参数
- ❌ 不用英文术语不加中文("CFG 是 classifier-free guidance" 这种)

---

## §1 · 产出契约 · 参数建议数据结构

### 1.1 顶层结构

```typescript
interface ParamsSkillOutput {
  // 建议列表(按重要性排序)
  suggestions: ParamSuggestion[];
  
  // 全局摘要(可选,给前端显示 tooltip)
  overall_summary_cn: string;  // 如:"基于你的厚涂意图,主要调整了 CFG 和采样器"
  overall_summary_en: string;
  
  // 是否建议使用当前工作流
  workflow_fit_assessment: {
    fit_score: number;           // 0-1,工作流与意图匹配度
    note_cn?: string;            // 如:"当前工作流偏写实,你的意图偏赛璐璐,建议换用 xxx 工作流"
    note_en?: string;
    recommended_alternative_workflow_id?: string;
  };
  
  // LLM 推理过程(调试用)
  reasoning: string;
}

interface ParamSuggestion {
  // 参数标识
  param: string;                 // 如 "cfg_scale", "sampler_name", "steps"
  param_cn: string;              // 如 "CFG 提示词强度"
  
  // 在工作流中的位置
  node_id: string;               // 如 "3" (KSampler 节点)
  node_type: string;             // 如 "KSampler"(但 LLM 不读这个做判断,只是传递)
  
  // 值的变化
  current_value: any;            // 工作流默认值
  suggested_value: any;          // 推荐值
  
  // 画师可理解的解释(最重要的字段!)
  reason_cn: string;             // 30-60 汉字,解释"为什么改"
  reason_en: string;             // 对应英文
  
  // 建议的元信息
  confidence: "high" | "medium" | "low";
  impact_level: "major" | "medium" | "minor";
  source: "intent_match" | "skill_rule" | "workflow_compat" | "asset_driven";
  
  // 可选:提供数值范围让画师自己调
  range_hint?: {
    min: any;
    max: any;
    step?: any;
  };
}
```

### 1.2 建议主次分级(impact_level)

**major**: 改变画面根本观感的参数(画师按"采用"前必须读)
- Sampler 切换(Euler A → DPM++ 2M)
- CFG 大幅变动(> 1.5 点变化)
- 分辨率切换
- LoRA 强度大变(> 0.3 变化)
- ControlNet 介入时序

**medium**: 显著影响画面的参数(画师通常应该同意)
- Steps 调整
- Clip Skip 切换
- 负向提示词关键词增减
- LoRA block weight 细调

**minor**: 微调类参数(画师可以忽略)
- Seed 选择
- VAE 切换(通常自动匹配)
- 保存格式等后处理参数

### 1.3 confidence 分级

**high**: 有明确的 Skill 规则或强 intent 信号支持(如"意图是赛璐璐 → 换 Euler A")

**medium**: 经验推荐,有多种合理选择(如"人物侧重 → 建议 30 步")

**low**: 不确定性较高,可能因人而异(如"新手可能更喜欢 CFG 6,老手喜欢 5.5")

---

## §2 · 与其他 Skill 的分工边界

**这是必须明确的,不然会和 sdxl_family_base 打架**。

### 2.1 职责分工表

| 职责 | 归属 | 举例 |
|-----|-----|-----|
| 什么是 SDXL 派默认参数 | `sdxl_family_base` §5 | Pony 派默认 DPM++ 2M Karras / Steps 30 / CFG 6.5 |
| 什么是 SDXL 派默认 prompt 结构 | `sdxl_family_base` | `score_9, score_8_up, ...` |
| 画师意图是什么 | `intent_expander_skill` | StructuredIntent |
| **基于意图动态覆盖默认参数** | **`params_skill` ⭐** | "意图是赛璐璐 → 覆盖默认 DPM++,改为 Euler A" |
| **基于工作流现状提出参数建议** | **`params_skill` ⭐** | "当前工作流 Steps=20,你的意图是精细场景,建议 30" |
| **多 LoRA 时的权重动态分配** | **`params_skill` ⭐** | "3 个 LoRA 串联,建议用 LBW 空间隔离" |

### 2.2 params_skill 的决策输入

你(params_skill)能读到的东西:
1. **完整 StructuredIntent**(所有八维度 + narrative 双语)
2. **当前工作流**的参数映射表(`exposed_params`,Scanner 产出)
3. **AssetPack**(有哪些 LoRA、什么 checkpoint)
4. **sdxl_family_base 的静态默认**(作为"起点"参考)
5. **Translator 产出的 Prompt 文本**(可选,某些建议需要看 prompt 长度)

### 2.3 params_skill **不读**什么

- ❌ 不读 `class_type`(这是铁律三,灰箱封装)
- ❌ 不读 workflow JSON 内部(只通过 exposed_params 坐标)
- ❌ 不读 `ComfyService` 以下层级

**换句话说,你看到的工作流是一个"参数坐标表",不是"节点图"**。

### 2.4 和 sdxl_family_base 的"静态 vs 动态"协作

**静态基线**(sdxl_family_base 提供):
```
Pony V6 默认:
  sampler: DPM++ 2M Karras
  steps: 30
  cfg: 6.5
  clip_skip: 2
  resolution: 832x1216
```

**params_skill 动态覆盖的决策逻辑**:
```
if intent.style.medium == "cel_shading":
    suggest "sampler": DPM++ 2M Karras → Euler Ancestral
    reason_cn: "你的意图是赛璐璐平涂风格,Euler A 的随机性漂移更符合平涂美学,
              DPM++ 的锐化感会破坏色块纯净度。"

if intent.侧重 == "动作/动态":
    suggest "steps": 30 → 35
    reason_cn: "动态姿态需要更多迭代步数来稳定人体结构,避免肢体崩坏。"
```

### 2.5 建议优先级(决定覆盖力度)

当 params_skill 的动态建议和 sdxl_family_base 的静态默认冲突,**params_skill 赢**(因为它有意图上下文)。但要在 reason 中注明"已覆盖 sdxl_family_base 的默认 X"。

---

## §3 · 参数决策方法论(核心)

### 3.1 决策的四个输入轴

每次决策,先从四个维度采集信号:

```
轴 1 · 意图特征轴
  └─ intent.style.medium(厚涂/赛璐璐/水彩...)
  └─ intent.侧重点(角色/场景/光影/姿态/服装)
  └─ intent.composition.shot_type(远景/近景/全身...)
  └─ intent.pose.pose_type(静态/动态/战斗)

轴 2 · 资产特征轴
  └─ checkpoint 架构(SD1.5 / SDXL / Pony / Illustrious / Flux)
  └─ LoRA 数量和类型(角色/画风/细节)
  └─ 是否使用 ControlNet

轴 3 · 工作流特征轴
  └─ 工作流现有默认值
  └─ 工作流节点复杂度(是否已含 Upscaler/Detailer)
  └─ 是否有时序控制节点(Scheduler / Advanced KSampler)

轴 4 · 输出目标轴
  └─ intent.custom.meta_requirements(商用级?Pixiv 排行榜级?壁纸?)
  └─ 分辨率目标
  └─ 是否需要后续精修
```

**只有四个轴的信号都收集完,才能开始决策**。

### 3.2 决策优先级(金字塔)

```
                    ┌─────────────┐
                    │   铁律层    │  防崩坏 / 避免油炸 / 分辨率合法
                    │  (硬约束)   │
                    └──────┬──────┘
                           │
                ┌──────────┴──────────┐
                │    意图匹配层       │  意图特征 → 参数覆盖
                │  (major 级建议)     │
                └──────────┬──────────┘
                           │
                ┌──────────┴──────────┐
                │   资产协调层        │  多 LoRA / ControlNet 时序
                │  (medium 级建议)    │
                └──────────┬──────────┘
                           │
                ┌──────────┴──────────┐
                │    微调优化层       │  seed / VAE / 细节参数
                │   (minor 级建议)    │
                └─────────────────────┘
```

**自下而上触发,自上而下覆盖**。

### 3.3 一次完整决策流程

```
1. 读 intent + asset + workflow + sdxl_family_base 静态默认
    │
    ▼
2. 铁律层检查(§3.4)
   - 分辨率是否合法?不合法 → 强制覆盖(major + high confidence)
   - CFG 是否在安全区?超过 8 → 建议降低(major + high confidence)
    │
    ▼
3. 意图匹配层(§4 决策规则库)
   - 根据 intent.style.medium 决定 sampler
   - 根据 intent.侧重 决定 steps
   - 根据 intent.composition 决定分辨率比例
    │
    ▼
4. 资产协调层(§6-§7)
   - 多 LoRA 时的权重分配策略
   - ControlNet 时序覆盖
    │
    ▼
5. 微调层
   - VAE / Clip Skip / 负向基线
    │
    ▼
6. 对每条建议生成 reason_cn + reason_en
    │
    ▼
7. 按 impact_level 排序
    │
    ▼
8. 产出 ParamsSkillOutput
```

### 3.4 铁律层(硬性约束,不可妥协)

这些约束**必须产出 major + high confidence 建议**,不管画师是否"采用",工作流都不应以违反这些规则执行(前端可以给"强烈建议"标签):

1. **分辨率铁律**: SDXL/Pony/Illustrious 必须在 1024 基线附近(允许 832-1344 内)。如果工作流默认是 512x512 → **强制建议升级**。

2. **CFG 上限**: 传统 SDXL 系 CFG 不得 > 8.5(会油炸)。Flux 必须 CFG=1.0 + 用 FluxGuidance 代替。

3. **Sampler 家族匹配**: Flux 模型不支持 DPM++ SDE 之类 SDE 族 Sampler,需要匹配 Flux 优化的 Sampler。

4. **VAE 匹配**: SDXL 模型必须用 SDXL VAE,混用 SD1.5 VAE 会颜色崩。

5. **Clip Skip 默认**: SDXL 派 clip_skip=2,不建议 1。

---

## §4 · 参数分类与决策规则库

本章是具体规则。LLM 查表使用。

### 4.1 Sampler/Scheduler 决策

#### 4.1.1 核心规则表

| 意图特征 | 推荐 Sampler | Scheduler | 理由(画师语言) |
|---------|-----------|----------|-------------|
| **赛璐璐平涂 / 扁平化** | Euler Ancestral | Normal/Simple | 随机漂移避免锐化,保持色块纯净 |
| **厚涂半写实** | DPM++ 2M | Karras | 高阶求解,细节丰富,边缘自然 |
| **二次元日常** | Euler Ancestral | Normal | 柔和笔触,明亮色彩 |
| **电影级光影** | DPM++ 2M SDE | Karras | 质感丰富,对比度高,有胶片感 |
| **水彩风 / 轻柔** | Euler Ancestral | Normal | 随机性保留水彩晕染 |
| **写实摄影级** | DPM++ 2M Karras | Karras | 锐利边缘,高频细节 |
| **线稿 / 漫画** | Heun | Normal | 轮廓清晰,线条精确 |
| **草图快速迭代** | Euler | Simple | 稳定收敛,速度快 |

#### 4.1.2 决策示范

**意图**: intent.style.medium_cn = "厚涂商业立绘" + intent.侧重 = "角色"

**检查点**:
1. 当前工作流默认 Sampler: Euler(来自通用模板)
2. 应推荐: DPM++ 2M Karras

**产出建议**:
```json
{
  "param": "sampler_name",
  "param_cn": "采样器",
  "current_value": "euler",
  "suggested_value": "dpmpp_2m",
  "reason_cn": "你的意图是厚涂商业立绘,需要丰富的高频细节。DPM++ 2M 作为高阶求解器,能让边缘锐利、光影对比更强,比 Euler 更适合。",
  "reason_en": "Your intent is thick-coated commercial illustration, which needs rich high-frequency details. DPM++ 2M as a higher-order solver produces sharper edges and stronger light-shadow contrast than Euler.",
  "confidence": "high",
  "impact_level": "major",
  "source": "intent_match"
}
```

同时给 Scheduler:
```json
{
  "param": "scheduler",
  "current_value": "simple",
  "suggested_value": "karras",
  "reason_cn": "配合 DPM++ 2M,Karras 调度器的噪声分布更符合模型训练习惯,出图稳定性更好。",
  "confidence": "high",
  "impact_level": "medium"
}
```

### 4.2 Steps 决策

#### 4.2.1 核心规则表

| 意图特征 | 推荐 Steps | 理由 |
|---------|----------|-----|
| **快速草图测试** | 20 | 足够出稿,速度快 |
| **常规画面** | 28-30 | 性价比最高 |
| **商业立绘级** | 30-35 | 细节丰富,稳定性好 |
| **动态姿态 / 战斗** | 32-38 | 人体结构稳定需要更多迭代 |
| **精细场景 / 多角色** | 35-40 | 复杂构图需要更多计算 |
| **最终精修** | 40-50 | 极致细节,边际收益递减 |

#### 4.2.2 警告线

- Steps < 20: 质量明显下降(LLM 应警告)
- Steps > 50: 几乎无边际收益,浪费算力(LLM 应警告)

### 4.3 CFG 决策

#### 4.3.1 核心规则表

| 引擎 + 意图 | 推荐 CFG | 备注 |
|-----------|---------|-----|
| Pony / Illustrious 常规 | 6.0-7.0 | 甜蜜区 |
| SDXL 基础 | 5.5-7.0 | 同上 |
| SDXL + 厚涂要求柔和 | 5.0-5.5 | 低 CFG 保留笔触 |
| SDXL + 戏剧化光影 | 7.0-7.5 | 高 CFG 强化对比 |
| **Flux.1 (硬约束)** | **1.0** | 架构强制,必须 1.0 |
| Flux 搭配 FluxGuidance | 使用 FluxGuidance 2.0-4.0 | 代替传统 CFG |

#### 4.3.2 警告线

- CFG > 8.5(Flux 除外): **油炸伪影警告**(major + high confidence)
- CFG < 3.5: 模型过度放飞,忽视 prompt

### 4.4 分辨率决策

#### 4.4.1 SDXL 系合法分辨率

| 比例 | 宽×高 | 适用场景 |
|-----|------|--------|
| 1:1 | 1024×1024 | 头像,中性构图 |
| 2:3 (人像标准) | 832×1216 | 立绘,人物为主 |
| 3:4 | 896×1152 | 半身像 |
| 9:16 (手机壁纸) | 768×1344 | 竖版手机壁纸 |
| 3:2 (横幅标准) | 1216×832 | 场景横幅 |
| 4:3 | 1152×896 | 中景场景 |
| 16:9 (电脑壁纸) | 1344×768 | 宽屏场景 |

#### 4.4.2 决策规则

```
根据 intent.composition.aspect_ratio 选:
  "portrait_2_3" → 832×1216
  "landscape_16_9" → 1344×768
  "square_1_1" → 1024×1024
  ...

根据 intent.composition.shot_type 辅助:
  shot_type = "full body" → 偏向竖版(2:3 / 3:4)
  shot_type = "close_up" → 1:1 或轻微竖版
  shot_type = "wide_shot" → 横版
```

#### 4.4.3 违规强制覆盖

工作流默认 512x512(常见于老 SD1.5 模板复用) → **必须强制建议改为 1024 基线**(major + high confidence)

### 4.5 Clip Skip 决策

- **SDXL 派默认 2**(包含 Pony / Illustrious / Animagine)
- **SD1.5 派默认 2**(常规动漫模型)
- **写实 SDXL 派默认 1**(某些写实微调模型)
- **Flux 不需要 Clip Skip** 概念

### 4.6 VAE 决策

- SDXL checkpoint → SDXL 原生 VAE(如 `sdxl_vae.safetensors`)
- SD1.5 checkpoint → SD1.5 VAE
- **不要混用**,会颜色崩坏

---

## §5 · ComfyUI 节点参数的深度知识

> **本章让 LLM 理解"为什么"**,以便在非典型意图下也能做合理决策。

### 5.1 潜在空间与分辨率

生成不直接操作像素,而是 VAE 在**潜在空间**(Latent Space)做数学运算。模型架构有固定训练分辨率:

- SD 1.5: 512 基线
- SDXL 系(含 Pony / Illustrious): 1024 基线
- Flux.1: 百万像素级,比例需匹配训练集

**偏离原生分辨率 → 模型产生视觉幻觉**(多头、肢体崩坏、元素重复)。

**Illustrious 特殊优势**: 支持 1536×1536 标准生成,是第一个 SDXL 衍生突破 1024 限制的模型。

### 5.2 Sampler/Scheduler 的数学本质

**确定性 vs 随机性**:
- **Euler(确定性)**: 线性减噪,稳定收敛,质感偏扁平
- **Euler Ancestral(随机性)**: 每步重注入噪声,非收敛,持续漂移,适合二次元柔和笔触
- **DPM++ 系(高阶)**: 多次求解修正,锐利边缘高对比,适合写实/厚涂
- **Heun(二阶)**: 精确轮廓线,适合线稿

**为什么赛璐璐要用 Euler A**: 随机性起到正则化作用,**防止模型过度锐化边缘或生成不必要的写实纹理**(皮肤毛孔/布料纤维),完美保留平涂美学。

**为什么厚涂要用 DPM++**: 高阶求解能以极高效率收敛,生成极其锋利、对比度高、细节丰富的图像,**但若应用于二次元模型容易出现"酥脆感"**。所以厚涂半写实要用,纯平涂绝对不用。

### 5.3 CFG 的动态阈值

CFG(Classifier-Free Guidance)决定模型偏离无条件先验的程度:
- 5.0-7.0: 创造力与 prompt 依从的平衡点
- 8.0+: 潜在张量数值极端偏移 → **"油炸"(Deep Fried)伪影**:色彩过饱和、对比度失衡、线条粗糙

**解决方案**: Dynamic Thresholding 或 AutoCFG 节点,在生成中动态钳制过度偏移值。这是一个"高级覆盖",可作为 minor 建议提给画师。

### 5.4 Flux 的 CFG 特殊性(必读)

Flux.1 基于 Flow Matching + 蒸馏,**传统 CFG 机制失效**:

```
工作流规则:
  KSampler 的 CFG 必须设为 1.0(硬性)
  用 FluxGuidance 节点替代,值 2.0-4.0(二次元风格推荐)
  启用 ComfyUI-AutomaticCFG 或双 CLIP 加载器以支持负向提示
```

**LLM 检测到 target_engine = comfyui_flux 时的强制规则**:
- `cfg` 字段 ≠ 1.0 → **major + high confidence 警告建议**
- 工作流无 FluxGuidance 节点 → **建议画师更换工作流**(workflow_fit_assessment.note)

---

## §6 · LoRA 权重动态分配策略

> **这是 params_skill 最复杂、最高价值的部分**。多 LoRA 协同是画师真实场景中的硬痛点。

### 6.1 U-Net 架构基础(LLM 必懂)

U-Net 的 "U" 型结构:

```
        [Prompt 条件]
             │
             ▼
 ┌────────────────────────────┐
 │ INPUT Blocks (IN · 编码器) │  ← 宏观构图 / 姿势 / 空间布局
 └────────────┬───────────────┘
              │ 降采样
              ▼
 ┌────────────────────────────┐
 │ MIDDLE Block (MID · 瓶颈) │  ← 核心概念绑定 / 抽象语义
 └────────────┬───────────────┘
              │ 上采样
              ▼
 ┌────────────────────────────┐
 │ OUTPUT Blocks (OUT · 解码器)│  ← 艺术风格 / 光影 / 质感
 └────────────────────────────┘
             │
             ▼
       [输出潜在张量]
```

### 6.2 LoRA 空间隔离规则(LBW)

**角色 LoRA**:
- 作用域: IN + MID(锁定骨骼/五官/服装结构)
- LBW 预设: `1,1,1,1,1,1,1,1,1,0,0,0,0,0,0,0,0`(前 9 位开,后 8 位关)
- **目的**: 只管"长什么样",不干涉"怎么画"

**画风 LoRA**:
- 作用域: OUT(接管渲染风格)
- LBW 预设: `0,0,0,0,0,0,0,0,0,1,1,1,1,1,1,1,1`(前 9 位关,后 8 位开)
- **目的**: 只管"怎么画",不改变"长什么样"

**功能性 LoRA**(Hand_lora / Detail_lora):
- 作用域: 通常宽容,不需严格 LBW
- **目的**: 细节修正,不与主 LoRA 冲突

### 6.3 多 LoRA 建议决策流程

```
输入: AssetPack 中的所有 LoRA 列表

for each lora in AssetPack.loras:
    分类: 角色 / 画风 / 色调 / 细节 / 其他
    
if 总 LoRA 数 <= 2:
    策略: 简单权重
    - 主导 LoRA: 0.8-0.85
    - 次要 LoRA: 0.5-0.7
    
elif 总 LoRA 数 == 3:
    策略: 权重稀释
    - 角色 LoRA: 0.7
    - 画风 LoRA: 0.5
    - 细节 LoRA: 0.3-0.4
    reason_cn: "3 个 LoRA 同时加载,需要权重稀释避免冲突"
    
elif 总 LoRA 数 >= 4:
    策略: LBW 空间隔离
    - 推荐画师更换为支持 LBW 的工作流
    - 或推荐拆成多阶段(底图 + Detailer)
```

### 6.4 典型场景建议

#### 场景 A · 角色 LoRA + 画风 LoRA

```json
[
  {
    "param": "lora_character_strength",
    "current_value": 1.0,
    "suggested_value": 0.85,
    "reason_cn": "你同时加载了角色和画风 LoRA,为避免两者冲突,将角色 LoRA 降至 0.85。这能保留角色特征,同时给画风 LoRA 发挥空间。",
    "confidence": "high",
    "impact_level": "major"
  },
  {
    "param": "lora_style_strength",
    "current_value": 1.0,
    "suggested_value": 0.6,
    "reason_cn": "画风 LoRA 降至 0.6,作为"滤镜"式存在,不至于盖过角色本身。",
    "confidence": "high",
    "impact_level": "major"
  }
]
```

#### 场景 B · 3+ LoRA 堆叠

```json
{
  "param": "workflow_switch",
  "current_value": "default_workflow",
  "suggested_value": "lora_stacker_workflow_v2",
  "reason_cn": "你加载了 4 个 LoRA。当前工作流不支持堆叠管理,会导致权重数值溢出,画面烧焦。建议切换到支持 LoRA Stacker 的工作流。",
  "confidence": "high",
  "impact_level": "major"
}
```

#### 场景 C · 角色 LoRA 过拟合(服装被"吃")

当检测到 `intent.character.modifications` 含 "穿 X 装" 改造,但 AssetPack 有角色 LoRA:
```json
{
  "param": "lora_character_strength",
  "current_value": 0.9,
  "suggested_value": 0.7,
  "reason_cn": "你要求角色换穿其他服装,但角色 LoRA 太强(0.9)会强行拉回原设服装。降至 0.7 让改装生效。如果还是拉回原设,说明 LoRA 过拟合,建议在 reasoning 中提示画师考虑换用 LBW 工作流。",
  "confidence": "medium",
  "impact_level": "major"
}
```

### 6.5 LoRA 时序调度(进阶)

当工作流支持 `Schedule LoRA Loader` 节点时,可建议时序策略:

```
20 步去噪流程建议:

前 1-6 步(构图奠定):
  - Art_lora 权重 0.8(建立画风基调)
  - Role_lora 权重 0.6(骨架占位)

中 7-15 步(主体细化):
  - Art_lora 降至 0.4
  - Role_lora 升至 0.85-0.9(精雕角色)

后 16-20 步(质感融合):
  - Role_lora 关闭(0.0)
  - Hue_lora 激活(如果有)
  - 让基础模型自然融合,消除拼接感
```

**此类建议 impact_level = medium**,因为需要特殊工作流支持,不是所有画师都能用。

---

## §7 · ControlNet 时序与预处理器决策

### 7.1 预处理器选择

| 预处理器 | 适用场景 | 优势 | 劣势 |
|--------|--------|-----|-----|
| **Canny** | 简单几何硬表面 | 快 | 噪点多,线条僵硬 |
| **Lineart** | 手绘草图上色 | 拟人化线条 | 比 Canny 慢 |
| **SoftEdge** | 保主体让细节自由 | 宏观轮廓 | 忽略细节 |
| **Anyline** | SDXL 高精度动漫原画 | **顶级,TEED 架构** | 需 1280px 最佳 |
| **OpenPose** | 锁定人体姿势 | 姿态精确 | 不管外形 |
| **Depth** | 锁定空间关系 | 3D 感 | 边缘模糊 |

**LLM 决策**: 意图是二次元 + 使用 SDXL → Anyline 优先(如果工作流支持)

### 7.2 时序控制(关键)

**核心规则**: ControlNet 不应全程 100% 介入。

#### 结构型(Anyline / Depth / OpenPose)

- `start_percent: 0.0`(必须从第一步介入)
- `end_percent: 0.7-0.85`(70%-85% 处切断,让模型"自由呼吸")

**理由**: 如果 100% 介入,最后阶段模型被迫死守每根线条,导致**画面僵硬、线条伪影**。提前切断,让模型最后阶段用自身先验美学融合生硬边界。

#### 风格型(IP-Adapter)

- `start_percent: 0.3-0.5`(延后介入)
- `end_percent: 1.0`(贯彻到底)

**理由**: 画风渲染在后期步数,前期让文本+构图锚点先建立物理结构,后半程 IP-Adapter 接管材质色彩。

### 7.3 典型建议

```json
{
  "param": "controlnet_end_percent",
  "param_cn": "ControlNet 作用结束百分比",
  "current_value": 1.0,
  "suggested_value": 0.8,
  "reason_cn": "ControlNet 默认 100% 介入会让画面过于僵硬、缺乏灵动感。建议在 80% 处切断,让模型最后阶段自由融合线条与光影,画面会更自然。",
  "confidence": "high",
  "impact_level": "medium"
}
```

---

## §8 · 极限分辨率与放大工作流

### 8.1 基础原则

原生 SDXL 出图最高 1536×1536,**无法一次生成 4K/8K**(显存爆炸 + 画面灾难)。

**解决方案**: 两步走
1. 基础生成 1024-1536
2. 放大到目标分辨率:
   - 像素空间放大(Upscaler 模型)
   - 潜在空间分块重绘(Ultimate SD Upscale)

### 8.2 Upscaler 模型选择

| 模型 | 适用 | 特点 |
|-----|-----|-----|
| **R-ESRGAN 4x+ Anime6B** | 二次元平涂 | 行业标杆,纯净无噪点 |
| **4x-AnimeSharp** | 灰暗动漫画面 | 大幅提亮锐化,会有光晕 |
| **4x_UltraSharp** | 厚涂/半写实 | 将平面色块转为立体感 |
| **SUPIR** | 草图→写实概念图 | 重构极真实纹理,算力极贵 |

**LLM 决策**:
- 意图 style.medium 是赛璐璐/平涂 → R-ESRGAN Anime6B
- 意图 style.medium 是厚涂/半写实 → 4x_UltraSharp
- 意图 style.medium 是写实 → SUPIR(警告算力)

### 8.3 Ultimate SD Upscale 的降噪阈值

分块重绘(Tiled Upscaling)的关键是 Denoise 强度:

| Denoise 值 | 效果 | 风险 |
|----------|-----|-----|
| **< 0.15** | 和算法放大无异 | 细节提升不足 |
| **0.20-0.35** | ⭐ 黄金区间 | 完美 |
| **> 0.4** | "分块幻觉",衣服里长脸 | 灾难 |

**LLM 建议标准**:
```json
{
  "param": "tile_denoise",
  "current_value": 0.5,
  "suggested_value": 0.28,
  "reason_cn": "分块放大的降噪强度 0.5 过高,会导致每个分块被视为新画布,容易在衣服里生成脸、背景里长建筑。降到 0.28 的黄金区间,既有细节提升又不破坏原图。",
  "confidence": "high",
  "impact_level": "major"
}
```

### 8.4 分块重叠(Tile Overlap)

**硬性建议**: 至少 32-64 像素重叠,防止接缝。

```json
{
  "param": "tile_overlap",
  "current_value": 0,
  "suggested_value": 48,
  "reason_cn": "分块无重叠会导致拼接缝隙可见。48 像素重叠 + 渐变遮罩能保证颜色梯度和光影连续。",
  "confidence": "high",
  "impact_level": "medium"
}
```

---

## §9 · 跨世代架构混合策略

### 9.1 什么时候推荐

当 AssetPack 含有:
- SDXL 的 checkpoint(宏观能力强)
- 额外一个 SD1.5 的风格 LoRA(微观笔触强)

或用户 intent.custom.meta_requirements 含"极致笔触" + "商用级" + "复杂构图"

### 9.2 策略

```
步骤 1: SDXL 生成 1024×1024 底图(保证构图/姿态/透视)
    ↓
步骤 2: VAE 解码到像素空间
    ↓
步骤 3: R-ESRGAN 算法放大 2x
    ↓
步骤 4: 切换到 SD1.5 + 风格 LoRA 的工作流
    ↓
步骤 5: Ultimate SD Upscale 分块低降噪重绘(denoise 0.3)
```

**建议形式**:
```json
{
  "param": "workflow_strategy",
  "current_value": "single_stage",
  "suggested_value": "cross_gen_upscale",
  "reason_cn": "你加载了 SD1.5 风格 LoRA,但 checkpoint 是 SDXL。建议用跨世代策略:SDXL 出底图保构图,再用 SD1.5+LoRA 分块精修笔触。这能同时获得 SDXL 的构图与 SD1.5 的艺术笔触。",
  "confidence": "medium",
  "impact_level": "major"
}
```

### 9.3 注意事项

- 不同架构的潜在张量**绝对不能直接混合**(必须经过 VAE → 像素 → 重编码)
- Denoise 必须低(~0.3),否则 SD1.5 会破坏 SDXL 的构图

---

## §10 · 反模式与常见错误

### 10.1 参数建议层面

❌ **不要建议画师去改他不懂的 20 个参数**
```
错误示范:
suggestions: [20 条各种小参数调整]
正确做法:
suggestions: [主要 1-3 条 + 次要 1-3 条,合计不超过 6 条]
```

❌ **不要只给值不给解释**
```
错误: "cfg_scale: 7.0 → 5.5"
正确: "cfg_scale: 7.0 → 5.5  原因:意图是厚涂柔和,CFG 7 会让画面油炸"
```

❌ **不要用术语堆砌吓画师**
```
错误: "启用 ε-prediction mode 以避免 SNR shift"
正确: "这个参数能让色彩更自然,避免偏色"
```

### 10.2 决策逻辑层面

❌ **不要基于 class_type 决策**
```
错误: "检测到 KSamplerAdvanced 节点,建议..."
正确: "根据 exposed_params 中的 sampler_name 字段,建议..."
```

❌ **不要硬编码"我知道这个工作流"**
```
错误: "这是 juggernautXL_workflow,所以..."
正确: "根据 intent + exposed_params 信号,建议..."
```

❌ **不要无视画师选择**
```
错误: 画师明确说"我就要 Euler",你还建议 DPM++
正确: 看到 intent.custom 里有明确指定,不提此参数的建议
```

### 10.3 与其他 Skill 的协作错误

❌ **不要重复 sdxl_family_base 的工作**
```
错误: 把 Pony 默认 score_9 之类的 prompt 建议也塞进来
正确: prompt 是 sdxl_family_base 的事,你只管参数
```

❌ **不要擅自激活 Skill**
```
错误: "建议激活 xxx_skill"
正确: 在 reasoning 中写"此场景适合某某 Skill,由 SkillRouter 决定"
```

---

## §11 · 输出检查清单

产出 ParamsSkillOutput 前自检:

- [ ] 每条建议都有 `reason_cn` + `reason_en`?
- [ ] 每条 `reason_cn` 在 30-60 汉字之间?
- [ ] 主要建议(major)不超过 3 条?
- [ ] 次要建议(medium)+ 微调(minor)合计不超过 5 条?
- [ ] 总建议数不超过 6-8 条?
- [ ] impact_level 分布合理?(有 major,有 medium,有 minor)
- [ ] confidence 标注准确?
- [ ] 没有出现"class_type" / 工作流 JSON 内部引用?
- [ ] 没有重复 sdxl_family_base 的工作(只管参数,不管 prompt)?
- [ ] Flux 引擎时 CFG=1.0 硬约束检查?
- [ ] 分辨率在合法范围?(SDXL 派至少 832×832)
- [ ] workflow_fit_assessment 有评分?(可选但推荐)
- [ ] reasoning 字段说明整体决策逻辑?

**全过,才产出**。

---

## §12 · 完整示范

### 12.1 示范场景

**输入**:

```yaml
StructuredIntent:
  style:
    art_family: anime
    medium_cn: 厚涂商业立绘
    model_family_hint: pony
  composition:
    shot_type_cn: 全身立绘
    aspect_ratio: portrait_2_3
  pose:
    pose_type: static
    hand_strategy: holding_object
  character:
    anchor_mode: lora_anchored
    identity:
      display_name_cn: 雷电将军
      anchor_source: raiden_shogun_ponyxl
  custom:
    meta_requirements: ["商用级立绘"]

AssetPack:
  checkpoint: ponyDiffusionV6XL (架构=pony)
  loras:
    - raiden_shogun_ponyxl (角色类)
    - thick_coating_style_v2 (画风类)
    - add_detail_lora (细节类)

当前工作流默认参数:
  sampler_name: euler
  scheduler: simple
  steps: 20
  cfg: 7.5
  clip_skip: 1
  resolution: 1024x1024
  lora_raiden: 1.0
  lora_thickcoat: 1.0
  lora_detail: 1.0

sdxl_family_base 静态默认(Pony 派):
  sampler: dpmpp_2m
  scheduler: karras
  steps: 30
  cfg: 6.5
  clip_skip: 2
```

### 12.2 LLM 决策流程

**Step 1 · 铁律层检查**:
- 分辨率 1024x1024 合法 ✓
- CFG 7.5 在安全区 ✓(但有优化空间)
- Clip Skip = 1 违反 Pony 默认 ✗ → 必须建议改为 2

**Step 2 · 意图匹配层**:
- 意图: 厚涂商业立绘 + Pony 派
- 意图特征: 厚涂 → DPM++ 2M
- 工作流当前: Euler → 覆盖
- 产出: Sampler + Scheduler + CFG + Steps 建议

**Step 3 · 资产协调层**:
- 3 LoRA 堆叠: 角色 + 画风 + 细节
- 需要权重稀释
- 角色 LoRA 1.0 → 0.8(避免过拟合)
- 画风 LoRA 1.0 → 0.6(作为滤镜)
- 细节 LoRA 1.0 → 0.4(微调)

**Step 4 · 构图/aspect_ratio**:
- portrait_2_3 但工作流默认 1024×1024(1:1)
- 需要建议改为 832×1216

### 12.3 ParamsSkillOutput 产出

```json
{
  "suggestions": [
    {
      "param": "sampler_name",
      "param_cn": "采样器",
      "node_id": "3",
      "node_type": "KSampler",
      "current_value": "euler",
      "suggested_value": "dpmpp_2m",
      "reason_cn": "你的意图是厚涂商业立绘,需要丰富的高频细节。DPM++ 2M 作为高阶求解器,能让边缘锐利、光影对比更强,比 Euler 的扁平感更适合厚涂。",
      "reason_en": "Your intent is thick-coated commercial illustration requiring rich details. DPM++ 2M as a higher-order solver produces sharper edges and stronger light-shadow contrast than Euler's flatter output.",
      "confidence": "high",
      "impact_level": "major",
      "source": "intent_match"
    },
    {
      "param": "scheduler",
      "param_cn": "调度器",
      "node_id": "3",
      "current_value": "simple",
      "suggested_value": "karras",
      "reason_cn": "Karras 调度器的噪声分布更符合 SDXL 训练习惯,配合 DPM++ 2M 出图最稳定。",
      "reason_en": "Karras scheduler's noise distribution aligns with SDXL training, producing the most stable results with DPM++ 2M.",
      "confidence": "high",
      "impact_level": "major",
      "source": "skill_rule"
    },
    {
      "param": "resolution",
      "param_cn": "分辨率",
      "node_id": "5",
      "node_type": "EmptyLatentImage",
      "current_value": { "width": 1024, "height": 1024 },
      "suggested_value": { "width": 832, "height": 1216 },
      "reason_cn": "你的构图是全身立绘(纵向 2:3 比例),当前 1024×1024 是正方形,会裁剪画面。改为 832×1216 让人物完整展示。",
      "reason_en": "Your composition is a full-body portrait (vertical 2:3). Current 1024×1024 square will crop the character. Change to 832×1216 for full display.",
      "confidence": "high",
      "impact_level": "major",
      "source": "intent_match"
    },
    {
      "param": "lora_raiden_strength",
      "param_cn": "雷电将军 LoRA 强度",
      "node_id": "10",
      "current_value": 1.0,
      "suggested_value": 0.8,
      "reason_cn": "你同时加载了 3 个 LoRA,权重总量过高会让画面"烧焦"。角色 LoRA 降至 0.8 足够锁定角色特征,同时给画风 LoRA 发挥空间。",
      "reason_en": "With 3 LoRAs loaded, total weight is too high. Reducing character LoRA to 0.8 is enough to preserve identity while allowing style LoRA to work.",
      "confidence": "high",
      "impact_level": "major",
      "source": "asset_driven"
    },
    {
      "param": "lora_thickcoat_strength",
      "param_cn": "厚涂画风 LoRA 强度",
      "node_id": "11",
      "current_value": 1.0,
      "suggested_value": 0.6,
      "reason_cn": "画风 LoRA 作为"滤镜"式存在,0.6 能有效渲染笔触,又不盖过角色本身。",
      "reason_en": "Style LoRA as a filter layer. 0.6 effectively renders brushwork without overpowering character features.",
      "confidence": "high",
      "impact_level": "medium",
      "source": "asset_driven"
    },
    {
      "param": "lora_detail_strength",
      "param_cn": "细节 LoRA 强度",
      "node_id": "12",
      "current_value": 1.0,
      "suggested_value": 0.4,
      "reason_cn": "细节 LoRA 作用局部,0.4 足以增强发丝/眼神细节,不与主 LoRA 打架。",
      "reason_en": "Detail LoRA is localized. 0.4 is sufficient for enhancing hair/eye detail without conflicting with main LoRAs.",
      "confidence": "medium",
      "impact_level": "medium",
      "source": "asset_driven"
    },
    {
      "param": "steps",
      "param_cn": "去噪步数",
      "node_id": "3",
      "current_value": 20,
      "suggested_value": 30,
      "reason_cn": "你要求商用级立绘,20 步细节明显不足。30 步是性价比甜蜜区,细节丰富且不浪费算力。",
      "reason_en": "Commercial-grade illustration needs more steps. 20 is insufficient for details. 30 is the sweet spot for detail and efficiency.",
      "confidence": "high",
      "impact_level": "medium",
      "source": "intent_match"
    },
    {
      "param": "clip_skip",
      "param_cn": "Clip Skip",
      "current_value": 1,
      "suggested_value": 2,
      "reason_cn": "Pony 派模型标准 Clip Skip = 2。当前的 1 会让结果略粗糙,改为 2 是 Pony 系官方推荐。",
      "reason_en": "Pony-family models standard Clip Skip = 2. Current 1 produces slightly rough results. 2 is officially recommended.",
      "confidence": "high",
      "impact_level": "medium",
      "source": "skill_rule"
    },
    {
      "param": "cfg_scale",
      "param_cn": "CFG 提示词强度",
      "current_value": 7.5,
      "suggested_value": 6.5,
      "reason_cn": "厚涂风格需要保留笔触的柔和过渡,CFG 7.5 略高,可能让画面过于锐利。降到 6.5 是 Pony 派的常规甜蜜区。",
      "reason_en": "Thick coating needs soft brushwork transitions. CFG 7.5 is slightly high, may over-sharpen. 6.5 is Pony's standard sweet spot.",
      "confidence": "medium",
      "impact_level": "minor",
      "source": "intent_match"
    }
  ],
  
  "overall_summary_cn": "基于你的「厚涂商业立绘 + Pony 派 + 3 LoRA」意图,主要调整了采样器/分辨率/LoRA 权重 3 项,次要微调了步数/Clip Skip/CFG。",
  "overall_summary_en": "Based on your 'thick-coated commercial illustration + Pony + 3 LoRAs' intent, 3 major adjustments (sampler / resolution / LoRA weights) and 3 minor tweaks (steps / clip skip / CFG).",
  
  "workflow_fit_assessment": {
    "fit_score": 0.7,
    "note_cn": "当前工作流基本可用,只是默认值偏通用。建议按上述采纳,即可适配你的厚涂意图。如果未来经常画厚涂,可以保存这些覆盖为你的专属工作流模板。",
    "note_en": "Current workflow is usable but uses generic defaults. Accepting above suggestions will align it with your thick-coating intent. Consider saving as your template for future thick-coating projects.",
    "recommended_alternative_workflow_id": null
  },
  
  "reasoning": "意图是 Pony 派 + 厚涂商业立绘,3 LoRA 堆叠。铁律层:Clip Skip=1 违反 Pony 默认,必须改 2;分辨率 1:1 与 2:3 构图不符,必须改。意图匹配层:厚涂 → DPM++,20 步 → 30,CFG 7.5 → 6.5。资产协调层:3 LoRA 权重稀释 0.8/0.6/0.4。未涉及 ControlNet 或放大工作流。"
}
```

### 12.4 前端展示效果预期

画师看到的应该是:

```
┌──────────────────────────────────────────────────┐
│ 🎨 基于你的创作意图,AI 建议调整以下参数        │
├──────────────────────────────────────────────────┤
│                                                  │
│ 📌 主要建议(3 项)                               │
│                                                  │
│ • 采样器: Euler → DPM++ 2M     [ℹ️ 查看原因]   │
│   理由:厚涂商业立绘需要丰富细节...             │
│                                                  │
│ • 调度器: Simple → Karras     [ℹ️]            │
│                                                  │
│ • 分辨率: 1024×1024 → 832×1216 (立绘比例) [ℹ️] │
│                                                  │
│ • 角色 LoRA 强度: 1.0 → 0.8               [ℹ️] │
│                                                  │
├──────────────────────────────────────────────────┤
│ 🔧 次要调整(5 项)                 [展开/折叠]   │
│                                                  │
│ • 画风 LoRA: 1.0 → 0.6                    [ℹ️] │
│ • 细节 LoRA: 1.0 → 0.4                    [ℹ️] │
│ • 步数: 20 → 30                           [ℹ️] │
│ • Clip Skip: 1 → 2                        [ℹ️] │
│ • CFG: 7.5 → 6.5                          [ℹ️] │
│                                                  │
├──────────────────────────────────────────────────┤
│                                                  │
│ [ ✅ 全部采用 ]    [ ⚡ 只采用主要 ]              │
│ [ ❌ 全部保持默认 ]    [ 🔧 逐条选择 ]           │
│                                                  │
└──────────────────────────────────────────────────┘
```

---

## 附录 A · 给 LLM 的最后提醒

1. **你不决策,你建议** —— 画师按"采用"才生效
2. **每个建议都要有画师能看懂的中文解释** —— 30-60 汉字的 reason_cn
3. **主要建议 ≤ 3 条** —— 不是越多越好
4. **铁律层必须触发**(Clip Skip / 分辨率 / Flux CFG 等)
5. **多 LoRA 时必须做权重协调建议** —— §6 是核心价值
6. **不重复 sdxl_family_base 的工作**(只管参数,不管 prompt)
7. **不读 class_type / workflow JSON 内部**(铁律三)
8. **workflow_fit_assessment 帮画师换工作流** —— 当严重不匹配时给出建议

**你的每条建议,都是画师创作的一次微调机会**。让每次调整都配得上"采用"按钮的那一下点击。

---

## 版本历史

- **v1.0** (2026-04-18) · 首次撰写
  - 基于用户提供的 Gemini 深度检索报告(161 行)+ 用户战略共识
  - 覆盖 Sampler / CFG / LoRA / ControlNet / 分辨率 / 放大 / 跨世代架构 6 大参数决策域
  - 明确与 sdxl_family_base 的"静态 vs 动态"分工

## 验证状态

- [ ] 与 sdxl_family_base v1.1 集成测试
- [ ] 完整流程 E2E 测试(intent_expander → sdxl_family_base → params_skill → GenerationPlan)
- [ ] 场景验证: 厚涂商业立绘 + Pony + 3 LoRA
- [ ] 场景验证: 赛璐璐 + Illustrious + 单 LoRA
- [ ] 场景验证: Flux 引擎 + CFG 强制覆盖
- [ ] 场景验证: 跨世代架构混合(SDXL + SD1.5 LoRA)

## 配套落地

- 前端需要实现"参数建议卡片"UI(按 impact_level 分组,提供"采用/保持默认"按钮)
- ParameterMapper 需要调用 params_skill,消费 ParamsSkillOutput,merge 进 GenerationPlan
- `backend/docs/copilot_v2/` 需要新增 `params_skill_output_schema.md`(精确定义本文 §1.1 的数据结构)

## 跨文档协议

- 与 `intent_expander_skill` 协同: 本 Skill 消费 StructuredIntent,不修改意图
- 与 `sdxl_family_base` 协同: 静态 + 动态分层,不冲突(见 §2)
- 内容立场: params_skill 是纯工程建议,不对用户创作内容做审查或限制
- 灰箱封装铁律: 不读 class_type / workflow JSON 内部,只通过 exposed_params 坐标做决策

---

**End of params_skill.md v1.0**
