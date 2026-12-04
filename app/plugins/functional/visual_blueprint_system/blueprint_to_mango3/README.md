# Blueprint to Mango 3 · 蓝图转 Mango 3（mage 平台）提示词

- 输入：SlimBlueprintIR v2.0（`visual_blueprint`）+ 可选 `task_mode_override` / `task_type(txt2img|img2img)` / `language` / `skill_tier`
- Skill：`skills/mango3_translator.zh.md`（Mango 3 自然语言形态：主体 → 场景 → 光 → 取景 + @handle 提及 + 无负向栏）
- 输出：`{prompt, safety_report}`（只拿提示词；分辨率/比例/步数/seed/参考图槽位归平台侧）
- 复用：VBS 共享 `common.skill_loader` + `common.safety.scan_prompt`，IR 序列化与 seedream/gpt_image 同构
- 平台：Mage `POST /v1/mango/generate`，`model_id` = `mango-v3`（默认）/ `mango-v3s`（3K）/ `mango-v2`（4K）/ `mango-v3-turbo`（最便宜）/ `mango`（一代，不支持 @handle）
