# Blueprint to Anima · 蓝图转 Anima 族提示词

- 输入：SlimBlueprintIR v2.0（`visual_blueprint`）+ 可选 `task_mode_override` / `task_type(txt2img|img2img)` / `language` / `skill_tier`
- Skill：`skills/anima_translator.zh.md`（官方顺序 + `@画师` + 外观绑定句；img2img 时 tag 形态不变，垫图由模板侧承载）
- 输出：`{prompt, safety_report}`
- 复用：VBS 共享 `common.skill_loader` + `common.safety.scan_prompt`，IR 序列化与 flux/cloud 同构
