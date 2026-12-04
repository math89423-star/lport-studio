# story_text 故事文本（执行侧，v0.2）

Suli 故事 skill 转正：`skills/suli/` 6 件为 Suli `skills/story/` 原样搬运
（`diff -r -q` 已验；逐项出处见 `skills/suli/PROVENANCE.md`，
`drama-director` 另含上游 LICENSE 与自带 PROVENANCE）。

- 发散：`creative-divergence/SKILL.md`
- 成稿：`short-drama-write/`（+references）
- 拆镜：`short-drama-storyboard/`
- 资产/审查：`short-drama-assets/`、`short-drama-review/`（本版仅作 system prompt 备查，未单独成段）
- 导演判断：`drama-director/`（文本参考）

CLI：`python -m app.plugins.functional.story_text.plugin --json '{...}'`
（需 Flask app context 取 LLM 配置；独立运行时自动建最小上下文）。

v0.2 配图：`edit_image`（垫图，单张改画底图）+ `ref_images`（参考图，多张只看不改）
+ `vlm_config_id`（空=复用 LLM 配置）；插件经 VLM 描述为文字后注入三段 prompts，
失败降级纯文本。输出 schema 未变，`story_report` 增 `images_analyzed`/`image_descriptions`。
