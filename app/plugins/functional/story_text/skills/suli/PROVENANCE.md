# skills/suli 出处说明（PROVENANCE）

本目录是 `story_text` 插件依赖的 6 个技能。这里逐项登记来源与许可，便于外部读者核对。

| 技能 | 来源 | 许可 | 说明 |
| --- | --- | --- | --- |
| `drama-director` | 上游 `kianaliang-dev/drama-director-skill`，`SKILL.md` 原样拉取 | MIT · Copyright (c) 2026 Kiana Liang | 同目录另有 `LICENSE` 与 `PROVENANCE.md`；本平台只执行其分镜设计部分，生图/生视频步骤一律跳过 |
| `creative-divergence` | 内部同源：Suli 项目 `skills/story/creative-divergence` | 随本仓库 MIT | 原样搬运，未改一字 |
| `short-drama-write` | 内部同源：Suli 项目 `skills/story/short-drama-write` | 随本仓库 MIT | 原样搬运 |
| `short-drama-storyboard` | 内部同源：Suli 项目 `skills/story/short-drama-storyboard` | 随本仓库 MIT | 原样搬运 |
| `short-drama-assets` | 内部同源：Suli 项目 `skills/story/short-drama-assets` | 随本仓库 MIT | 原样搬运 |
| `short-drama-review` | 内部同源：Suli 项目 `skills/story/short-drama-review` | 随本仓库 MIT | 原样搬运 |

搬运时的校验方式：`diff -r -q` 逐目录比对，结果记录在
`app/plugins/functional/story_text/README.md`。除 `drama-director` 外，其余 5 件
未登记外部上游；若日后引入第三方来源，请在本表补一行，并把原许可文件一起放进来。

## 本目录不含什么

- **只包含通用故事技能**。私有部署专用的文本与配置不随公开仓库分发；
  公开检出中 `video/` 子目录为空。
- `drama-director` 中 Step 3 / 4.7 / 5 的生图、生视频、轮询动作与本项目
  「只编排、不直接调生成 API」的边界冲突，执行时跳过。

## 同步义务

Suli 侧更新这些技能时，重新拷贝覆盖，并同步更新本文件与
`app/plugins/functional/story_text/README.md` 里的校验记录；
两边内容不一致时以 Suli 侧为准。
