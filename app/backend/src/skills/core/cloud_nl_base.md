---
skill_id: cloud_nl_base
skill_type: core
compatible_families: [gpt_image, seedream, cloud]
priority: 0.95
activate_when:
  - asset_pack.checkpoint.architecture.family in ["gpt_image", "seedream", "cloud"]
  - target_engine == "cloud"
  - dimensions.style.values.model_family_hint in ["gpt_image", "seedream", "natural_language"]
verified_by_user: false
verified_recipes_tested: 0
author: project_maintainer
version: 1.0
last_updated: 2026-10-14
---

# Cloud NL Base · Seedream + GPT Image通用自然语言提示词规则

> **This Skill is MANDATORY for any creation targeting cloud natural-language image models** (Seedream / GPT Image系，通用自然语言提示词）。
>
> LLM reading this: output ONLY prompt text. 云端生成位（size / quality / steps / guidance / seed 等）在 l-port 当前阶段**留空**，不管参数，只拿提示词。

---

## §1 · 定位（LLM MUST KNOW）

- 本 skill 只管 **prompt 文本**，不管云端生成参数。不要输出 `size/quality/CFG/steps/sampler` 决策。
- Seedream 与 GPT Image 共用“通用自然语言”形态：**完整英文段落**，3–6 句，而非 Danbooru tag 堆砌。
- 两者都不吃：`score_9` / `masterpiece, best quality` 开头 / 下划线 tag / `(word:1.3)` 权重 / `BREAK` / `@画师` / 负向长串。

## §2 · 生成 Prompt 结构（txt2img）

```
[第1句：主体 + 人数 + 外观 + 服装 + 姿态，一句话讲清谁在干什么]
[第2–3句：场景 + 道具 + 空间关系，电影级具体描写]
[第4句：光影（光源 + 方向 + 色温 + 对人物的效果）]
[第5句：氛围 + 镜头 + 画质收尾（如 cinematic composition, highly detailed）]
```

**示范**：

```
A young woman with long silver hair wearing a white summer dress stands in a moonlit
garden filled with stone lanterns and falling petals. Fireflies drift above mossy
paths while distant trees fade into soft mist. Moonlight comes from the upper left,
casting gentle rim light on her hair and soft shadows on the ground. Magical serene
atmosphere, wide cinematic composition, highly detailed anime-style illustration.
```

## §3 · 编辑 Prompt 结构（img2img / edit）

- 以编辑动词开头，明确“保留什么、改什么”：

```
Edit the image: keep [保留的主体/构图/人物身份], change [要改的服装/背景/姿态/风格] to [目标描述].
[补一句场景 + 光影保持一致的要求].
```

**示范**：

```
Edit the image: keep the same girl and composition, change her school uniform to a
red summer dress with sandals. Keep the sunset park background and warm golden
lighting consistent, natural soft shadows.
```

## §4 · 语言规范

- 全英文完整句子，首字母大写，句号分隔；禁止中英混写直出（中文先翻英文）。
- 具体 > 抽象：`warm rim light from the left` 永远优于 `good lighting`；`standing with hands folded` 优于 `nice pose`。
- 排他用行内句：`without text, without watermark, without extra fingers`，而不是单独 negative 段。
- negative 字段统一输出空字符串（云端忽略负向；确需排他走行内 `without ...`）。

## §5 · Seedream / GPT Image 差异（当前阶段只记差异，不做参数）

| 维度 | Seedream 倾向 | GPT Image 倾向 |
|------|--------------|---------------|
| 文体 | 审美段落，氛围词可稍多 | 指令+描述混合，事实性更强 |
| 编辑 | 场景延续性描述优先 | 动词指令优先（Edit/Change/Keep） |
| 排他 | 行内 `without ...` | 行内 `without ...`（同） |
| 参数 | 留空 | 留空（含 size/quality/moderation） |

- 当前 l-port 生成位留空：两者差异只体现在措辞倾向，不输出任何参数 JSON。

## §6 · 反模式

| 反模式 | 为什么错 | 正确做法 |
|-------|--------|--------|
| ❌ tag 堆砌直出 | 云模型按tag理解差 | 翻成完整句子 |
| ❌ 权重/`BREAK`/`@` | 云端忽略或误读 | 行内强调（同义展开） |
| ❌ 中文裸奔 | 云端英文理解最稳 | 先翻英文再组段 |
| ❌ 单独 negative 长串 | 云端基本忽略 | 行内 `without ...` |
| ❌ 顺手定 size/quality | 生成位留空 | 只给 prompt |

## §7 · LLM 自检清单

- [ ] 输出是 3–6 句英文段落（生成）或 Edit 指令（编辑）？
- [ ] 无 score_/masterpiece 开头、无 tag 堆砌、无权重、无 BREAK、无 `@`？
- [ ] 排他是否用行内 `without ...`，negative 是否为空？
- [ ] 是否顺手输出了参数？如有，删除（留空）。
- [ ] 用户原话主体是否逐字保留并翻译？

---

**版本历史**
- v1.0 (2026-10-14) · 首版：Seedream + GPT Image 通用NL，云端生成位留空。待云端实测回填措辞差异。

**验证状态**
- [ ] Seedream 生成提示词跑通验证
- [ ] GPT Image 生成/编辑提示词跑通验证
