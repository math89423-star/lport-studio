# Blueprint to NovelAI · 蓝图转 NovelAI Anime tag 提示词

- 输入：SlimBlueprintIR v2.0（`visual_blueprint`）+ 可选 `task_mode_override` / `task_type(txt2img|img2img)` / `language` / `skill_tier`
- Skill：`skills/novelai_translator.zh.md`（NovelAI 质量栈 + `by` 画师 + UC 负向；img2img 时 tag 形态不变，垫图由模板侧承载）
- 输出：`{prompt, safety_report, base_prompt, character_prompts}`
- 复用：VBS 共享 `common.skill_loader` + `common.safety.scan_prompt`，IR 序列化与 flux/cloud 同构

## 分角色提示词（NovelAI V4+ Multi-Character Prompting）

NovelAI V4 起的生图 API 支持把提示词拆成 **base prompt（画面层）** 与 **character prompt（角色层）**，
官方用它来减少角色之间的信息串味（多角色同框时扁平单条会让 A 的发色/瞳色/衣服糊到 B 身上）。

本插件按该形状交付：

| 输出 | 含义 | 消费方 |
|---|---|---|
| `prompt` | **扁平单条**（画面层 + 角色层拼回，人数 tag 后接角色块） | 旧链路（只吃单条提示词的引擎/工具） |
| `base_prompt` | 画面层：质量栈 + 人数 + 场景 + 光影 + 风格/画师 | NovelAI V4+ 的 `v4_prompt.caption.base_caption` |
| `character_prompts` | 角色层：`[{prompt, negative?, position?}]`，顺序 = 画面顺序（上到下、左到右） | NovelAI V4+ 的 `v4_prompt.caption.char_captions` + `v4_negative_prompt` 1:1 |

规则（skill 里钉死，插件只做拼接）：

- 人数 tag（`1girl`/`2girls`/`1girl, 1boy`）**只在 base**，多数字 tag 按加总校验块数；角色块里只写 `girl`/`boy`/`other`，不带数字。
- 两层内容**不许重叠**：角色专属 tag 只出现在角色层。
- 角色交互用 `source#` / `target#` / `mutual#` 前缀写在对应角色块里。
- 角色专属负向（`negative`，防肢体崩坏 + 防串味点名）可选：没有就不带键。
- 角色位置（`position` `{x,y}`）可选：给了才置 `use_coords=true`；V4/V4.5 只认 5x5 网格。
- LLM 没吐 `<<<CHAR>>>` 块（老格式）→ `character_prompts` 为空、`prompt` 原样，**行为与旧版完全一致**。

下游接线：

- 云端 provider：`app/backend/src/infrastructure/adapters/engine/providers/novelai_provider.py`
  （读 `base_prompt` + `character_prompts`，成对才走分层；只有角色块没有 base 时退回扁平，避免重复污染）
- 线格式核心：`app/backend/src/core/novelai_char_prompts.py`
- 拼接口径：`app/plugins/functional/visual_blueprint_system/common/char_prompts.py`
- 官方口径：<https://docs.novelai.net/en/image/multiplecharacters/>
