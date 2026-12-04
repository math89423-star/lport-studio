# Blueprint to Seedream · 蓝图转 Seedream 通用自然语言提示词

- 输入：SlimBlueprintIR v2.0（`visual_blueprint`）+ 可选 `task_mode_override` / `task_type(txt2img|img2img)` / `language` / `skill_tier`
- Skill：`skills/seedream_translator.zh.md`（生成段落 / Edit 指令双形态）
- 输出：`{prompt, safety_report}`（只拿提示词，不管云端生成参数）
- 复用：VBS 共享 `common.skill_loader` + `common.safety.scan_prompt`，IR 序列化与 flux/cloud 同构
