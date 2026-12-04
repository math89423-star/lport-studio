# Prompt Vision 节点演进路线

> 状态：v1.4.0 起，本插件正在从「图像反推 prompt 工具」演进为「图像语义入口节点」。本文档定义节点定位、阶段目标与暂缓事项。
> 维护者：math89423-star
> 最近更新：2026-05-14

---

## 1 · 节点定位

### 1.1 当前定位（不再准确）

> 输入图片 → 输出 prompt 字符串

这是 v1.0–v1.3 的实际形态，把节点视为 caption 工具。

### 1.2 实际定位（路线终点）

> 图像生成管线中的「图像语义入口节点」 / 「参考图理解中枢」

它在管线里承担的事不是"再生成一次图"，而是**把图像转换成可被下游消费的语义控制信号**：

- 统一参考图理解（多个下游节点不再各自看图）
- 统一模型适配（同一事实卡 → cloud / flux / sdxl 多变体 prompt）
- 统一风格 / 角色 / 场景的语义转写
- 为后续生成、修复、检索、评测提供标准输入

### 1.3 关键认知调整

| 维度 | 旧认知 | 新认知 |
|---|---|---|
| 节点的资产 | prompt 字符串 | 结构化事实卡（fact_card） |
| prompt 字符串地位 | 唯一输出 | fact_card 的低成本副产品 |
| 优先级 | 单点质量（如面部安全闭环） | schema 稳定性 > 多模型变体 > 单点质量 |
| 改进切入面 | skill.md 自然语言约束 | stage 1 结构化输出契约 |

理由：任何 cloud / flux / sdxl prompt 都能从 fact_card 再生成一遍，成本几乎为零；fact_card 自身丢了只能重新看图。所以真正值得打磨的是事实卡的 schema 稳定性、字段语义清晰度、降级路径。

---

## 2 · 现状快照

### 2.1 已完成

- 多 skill 架构（core / prompt × {general, composition_pose, style_reference, character_design, scene_environment} × {flux, sdxl, cloud}）
- 两阶段执行（stage 1 抽事实卡 → stage 2 转写为 prompt）
- 后处理 LLM 自检（手指、衣摆、武器、抽象背景、小物体 5 项）
- core_vision.zh.md v1.4.0：面部三分法、模糊词禁词清单、遮挡具名化规则

### 2.2 已知缺口

- stage 1 输出仍是自由文本，stage 2 仍能"自由解释"事实卡，禁词靠 skill prompt 约束（不强制）
- 后处理自检不覆盖面部安全闭环
- 节点对外只有 `prompt: str` 单输出，下游无法消费结构化信息
- stage 2 转写器仍要看 skill 文档判断面部，无法把判定权下沉到 stage 1

### 2.3 验证用例（暴露问题的实测样本）

| 图像类型 | 应判定 | v1.4.0 实测倾向 | 处理方案归属 |
|---|---|---|---|
| 二次元侧脸 + 浅肤色平整面 | A 类（侧脸清晰可见） | 偶发误判为"五官不可辨" | P0 stage 1 契约 |
| 戴口罩人物 | B 类，occluder=口罩 | 易写成无具名"被遮挡" | P0 stage 1 契约 |
| 绘制背影 | C 类，back_view=true | 易错写"模糊处理" | P0 stage 1 契约 |
| 水面倒影朦胧轮廓 | 非主体面部，blur 修饰背景 | 词根易污染主体面部 | P0 上下文 guard |

---

## 3 · 路线分阶段

按"决定天花板"的程度排序，**P 越小越先做**。

### P0 · 决定节点天花板（必做，无替代方案）

P0 的目标是把 fact_card 立成节点的第一公民输出，不再让它做 stage 2 的临时变量。

**P0.1 · fact_card schema 固化**

- 在 `core/schemas.py` 新增 `FactCard` pydantic 模型
- 字段（首版）：
  - `image_type` · `task_hint` · `aspect_hint`
  - `subjects: List[Subject]`，每个 Subject 含：
    - `id` · `role` (`primary`/`secondary`/`background`) · `position`
    - `face_classification: Literal["A", "B", "C"]`
    - `face_classification_reason: str`
    - `visible_features: List[str]`
    - `occluder_name: Optional[str]`（B 类必填）
    - `back_view: bool`
    - `safe_face_description_zh: str`
    - `safe_face_description_sdxl: List[str]`
    - `forbidden_face_terms: List[str]`
  - `background`：`type` · `blur_allowed_targets` · `distant_focus`
  - `style`：`illustration` · `mood`
  - `meta`：`schema_version` · `derived_at` · `confidence_summary`
- schema 版本独立维护，**向后兼容**：新增字段必须可选，删除字段需经过一个版本周期的 deprecation

**P0.2 · stage 1 输出契约改造**

- stage 1 system prompt 强制要求输出格式：
  - `<fact_card>` JSON 块（machine-readable）
  - `<natural_summary>` 自然语言段（human-readable，调试用）
- 新增 `_parse_fact_card(raw_text) -> FactCard | None`，三种降级：
  - JSON 块缺失 → 返回 None，stage 2 退回 v1.3 自由文本路径
  - JSON 损坏 → 返回 None
  - subjects 为空 → 返回带空列表的 FactCard，guard 跳过 subject 维度检查
- core_vision.zh.md 升级到 v1.5：新增 §16「Stage 1 结构化事实卡输出契约」

**P0.3 · 节点 IO 契约升级**

```
inputs:
  image_path: any
  llm_config_id: str
  task_type: enum
  target_model: enum
  language: enum
  output_mode: enum {text, json, both}    # 新增
  strict_face_guard: bool                 # 新增

outputs:
  prompt_text: str
  fact_card: dict (FactCard.model_dump)   # 新增
  safety_flags: List[str]                 # 新增
```

下游节点能选择消费 `prompt_text`（接生图模型）、`fact_card`（接评测 / 检索 / 重写节点）、或两者都拿。

**P0.4 · 上下文感知的 face safety guard**

- 替换当前纯禁词后处理
- 输入：`prompt_text` + `fact_card`
- 规则：
  - A 类主体：禁 `面/脸/face` 与 `遮挡/模糊/不可辨/blur/obscured/covered` 共现
  - B 类主体：要求出现 `occluder_name` 字面值，禁 `模糊/马赛克/矩形/色块`
  - C 类主体：允许 `不展开/以轮廓呈现/背身`，禁 `模糊处理/五官不可辨/rectangular blur`
  - 白名单对象（`background.blur_allowed_targets`）：完全放行
- 触发改写：定位到具体 subject，调用 `safe_face_description_*` 做局部替换，**不重写整段**

---

### P1 · 决定节点的可编排性

P1 的目标：让"加一个新目标模型"成为加一个转写函数的事，而不是改两阶段流程。

**P1.1 · stage 2 拆成纯转写器**

- stage 2 不再传图、不再判断面部
- 接口：`def render_prompt(fact_card: FactCard, model: str, lang: str) -> str`
- 每个目标模型一个 renderer：`render_flux` / `render_sdxl` / `render_cloud`
- prompt skill 文档退化为转写器的"风格说明书"，不再承担判定职责

**P1.2 · prompt_text 标记溯源**

- 输出层加 `derived_from_fact_card_version: str`
- 下游评测节点可据此判断 prompt 是否基于过期事实卡

**P1.3 · 多变体输出**

- `output_mode=both` 时，可选输出 `model_variants: {flux, sdxl, cloud}`
- 同一 fact_card 一次性渲染三套，省一次看图

---

### P2 · 决定节点的长期价值

P2 把节点从"工具"推进到"可复用基础设施"。

**P2.1 · 反推闭环 / 自动评测**

- 新增 evaluator 节点（独立插件，不在本节点内）：
  - 输入：原图 fact_card + 生成图 fact_card
  - 输出：差异报告（主体数量 / 构图 / 角色外观 / 场景锚点 / 风格漂移）
- 让"像不像"从人眼判断变成 fact_card 字段比对

**P2.2 · 资产沉淀**

- fact_card 可选入库（沿用 `instance/lport_desktop.db`，按 [[reference_database_paths]] 规约）
- 向量化检索：fact_card 摘要 → embedding，支持「相似风格 / 相似角色 / 相似场景」召回
- 这一步要求 fact_card schema 已经稳定，所以排在 P2 而不是 P1

**P2.3 · 数据标注流水线**

- fact_card → LoRA 训练数据预标注
- fact_card → 提示词数据库
- 这一层不属于节点本身，是节点喂出来的下游能力

---

### P3 · 单点质量项（持续做，不阻塞前置阶段）

把以前认为是开发主线的事，归位成"事实卡的验收维度"。

- 面部安全闭环（已有 v1.4.0 基础）
- 手部安全（手指数量、握持判定）
- 道具误判（光带 vs 武器）
- 服装归属（衣摆 vs 袜子）
- 抽象背景 vs 真实空间

每一项的实施方式：在 fact_card 对应字段上加约束 + 在 guard 里加上下文规则。**不再单独迭代 skill.md 自然语言约束**，因为 v1.0–v1.4 的实测证明：自然语言约束是软的，结构化字段才是硬的。

---

## 4 · 暂缓事项（明确不做）

| 事项 | 暂缓理由 |
|---|---|
| 继续迭代 skill.md 禁词清单 | v1.4.0 已经够用，再加只是边际收益 |
| 把 stage 1 prompt 翻译成纯 JSON-only 输出 | 会丢掉调试可读性，先用 JSON + natural_summary 混合形态 |
| 引入第二个 LLM 调用做面部专项审核 | 加倍成本，被 P0.4 上下文 guard 替代 |
| 把后处理改成全文 LLM 重写 | 越权风险大，被 P0.4 局部替换替代 |
| 立刻支持视频 / 多图输入 | 不在节点定位内，由独立节点承担 |

---

## 5 · 节点价值边界（实话部分）

它**不能**单独解决：

- 生图模型本身理解能力不够
- 提示词写得再好也无法完全复现原图
- 多角色一致性
- 手部 / 结构崩坏
- 局部重绘接口能力不足
- 不同模型间风格漂移

它的位置类似工厂里的「标准化分拣与标注工位」——不是最终生产设备，但缺它后面所有工位都会混乱。

---

## 6 · 版本节点

- v1.4.0（已发布）· 面部三分法 + 禁词清单 + 双人物花海规则
- v1.5.0（P0 目标）· stage 1 结构化输出契约 + fact_card schema + 上下文 guard + 双输出节点
- v1.6.0（P1 目标）· stage 2 拆纯转写器 + 多变体输出
- v2.0.0（P2 目标）· 节点 + 评测 + 检索三件套，从工具升级为基础设施

---

## 7 · 决策记录

- **2026-05-14** · 从「单点质量驱动」切换到「结构化资产驱动」。触发事件：第四轮花海双人物测试中，v1.4.0 的禁词约束仍被 stage 2 越权写回"五官不可辨"；意识到 prompt 字符串只是 fact_card 的副产品，问题根源在于 stage 1 输出契约不够硬。
- **2026-05-14** · 暂缓 v1.5 实现，先固化路线（即本文档）。理由：v1.0–v1.4 缺少明确路线导致改进散点化。
