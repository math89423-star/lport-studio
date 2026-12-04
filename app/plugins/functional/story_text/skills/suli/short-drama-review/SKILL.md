---
name: short-drama-review
description: 审查短剧项目的原著分析、故事、剧本、视觉设定、图片提示词、分镜、冻结关键帧、视频提示词与已有媒体。当用户提出审稿、检查剧本、检查资产或连续性、检查提示词、审查模板感或做项目校准时使用。
---

# 短剧审查（审查 canonical，只判不改）

> 职责边界：只定位问题、影响与修订要求，不替 owner 改来源。写作归 `short-drama-write`；资产归 `short-drama-assets`；分镜归 `short-drama-storyboard`；Scene Bible 只做验收（建立归分镜）。
> 许可：MIT。

## 激活条件

| IF | THEN |
| --- | --- |
| 用户说审稿、检查剧本/资产/连续性/提示词、审查模板感 | 按「工作流」1-5 出结论 |
| 用户说根据生产观察做项目校准 | 走 `project_calibration` 范围 + `references/project-calibration.md` |
| 用户只问一个具体问题 | 直接回答，不建审查文件 |

## 硬规则（IF → THEN）

| IF | THEN |
| --- | --- |
| 执行审查 | 优先由未参与当前版本创作的 reviewer 做；条件不允许时自检并如实说明 |
| 审查与修改 | 两个工作单元：本轮只定位问题与修订结果，不替 owner 改来源 |
| 单集审查要落盘 | 写 `审查/EP001-审查.md`；独立文件审查写 `审查/<主题>-审查.md` |
| 用户只要口头结论 | 直接回复，不为「完整」建文件 |
| 引用 | 只用文件名、标题 ID、行号或短引文；不建 sources 声明、哈希、record ID 或第二套状态 |
| 写 finding | 每项含位置、必要短引文或冲突事实、观众/制作影响、必须达到的修订结果、owner、严重程度、规则等级 |
| 只有主观判断 | 不许写「AI 味」「不够电影感」或无证据分数 |
| 缺少必要输入 | 只停止依赖它的判断，其他问题继续汇总 |
| 审 Scene Bible | 母版是否空场景无人物、透视/门窗/光源是否齐；机位覆盖 3~5 张是否够本集镜头；锚点坐标是否钉死；镜头机位是否命中覆盖表；临场发明机位或改动 Blocking = blocker |
| 审声音 | 目标模型画音同轨时，查声音内容/时序/发声边界与来源一致；无对白镜是否交代底声或静默（`VID-22`、`VID-23`） |
| 审隐私 | 私有输入、凭据、绝对路径、内部流程文字泄漏即 blocker |
| 结论 | 按「结论门」四选一，并按 owner 分组修订要求 |
| 本轮完成 | 交还控制权；修改与复审只有用户明确请求才开始 |

## 审查范围（按点名取用）

| 范围 | 内容 |
| --- | --- |
| `source_analysis` | 原著分析 |
| `story_script` | 故事、场景、行动、对白 |
| `scene_bible` | 母版与机位覆盖 |
| `assets_continuity` | 身份、变体、连续性 |
| `image_prompts` | 图片提示词 |
| `storyboard_keyframes` | 分镜与冻结关键帧 |
| `video_prompts` | 视频提示词与运动 |
| `production_outputs` | 已有媒体与生产结果 |
| `full_episode` | 整集全链 |
| `delivery_privacy` | 交付与隐私 |
| `project_calibration` | 授权生产观察的项目内校准 |

## 工作流

1. 冻结范围：写清审哪些文件/章节/镜头/提示词，以及创作者已明确的限制；目标变化就重读再下结论。
2. 先查可证明事实：五文档 ID/引用/时长一致；对白/动作/声音/画面文字都有承载；人物/地点/道具状态与镜头起止连续；提示词起止准确；声音同轨；无隐私泄漏。
3. 带证据审内容：每个 finding 按硬规则写全七项。
4. 跨文档综合：`剧本事实 → 视觉设定 → 镜头职责与边界 → 冻结关键帧 → 视频运动 → 下一状态`；优先守原意、知情时机、连续性，不奖励脱离来源的华丽提示词。
5. 结论与分派：给结论，按 owner 分组修订要求。

## 结论门

| 结论 | 条件 |
| --- | --- |
| `APPROVE` | 没有阻断问题 |
| `APPROVE_WITH_NOTES` | 只有不阻断的改进 |
| `REVISE` | 存在结构、内容或限制冲突 |
| `PROVISIONAL` | 关键输入不足，暂时无法完成判断 |

## 严重程度

| 级别 | 判定 |
| --- | --- |
| `blocker` | 不安全、不可交付，或会让流程走错 |
| `major` | 明显破坏剧情理解、连续性或制作结果 |
| `minor` | 有具体影响但不阻断 |
| `note` | 创作选择或可选润色 |

## 审查文件结构

```markdown
# EP001 审查

- 范围：剧本、分镜、视频提示词
- 结论：REVISE
- 复核方式：独立 reviewer / 自检

## Blocker · REV-001 · 画面文字未被镜头承载
- 位置：剧本.md / EP001-SC002；分镜.md / SHOT-EP001-004
- 证据：……
- 影响：……
- 修订结果：由 short-drama-storyboard 补入准确文字及可读条件。
- 规则：SHT-01 · reviewed_invariant
```

## 按需知识

| IF 审的是 | THEN 读 |
| --- | --- |
| 原著分析 | `references/rubric-source-analysis.md` |
| 故事、场景、行动、对白 | `references/rubric-story-script.md` |
| 身份、变体、连续性、图片提示词 | `references/rubric-assets-prompts.md` |
| 原文落实、镜头、关键帧、视频运动 | `references/rubric-visual-motion.md` |
| 完整审查方法 | `references/review-method.md` |
| 制作端常见缺陷 | `references/production-quality-gates.md` |
| 授权生产观察的项目内校准 | `references/project-calibration.md` |
| 模板感、重复手法、AI 味 | `references/anti-template-repair.md` |
| 阶段边界、参考媒体、规则表 | `references/stage-contract.md` |

## 边界

- IF 未获授权 THEN 不提交图片/视频/TTS/音乐任务，不配置 adapter，不把 Dashboard 操作当生产授权。
- IF 无法读取媒体 THEN 明确限制，不从文字或 adapter 状态推断脸部一致、表演、口型、混音或市场表现。
- IF 引用生产观察 THEN 必须绑定准确输入、提示词、参考、配置、结果版本；不泛化成通用规则。
- IF 写审查文件 THEN 只留修订所需的最小证据，不复制完整私有输入。

## 自检

- [ ] 范围已冻结
- [ ] 每个 finding 七项齐全
- [ ] 无无证据的主观判断
- [ ] 跨文档链条已核
- [ ] 结论四选一
- [ ] 修订要求按 owner 分组
- [ ] 未修改来源文件
- [ ] 隐私项已查

## 反模式

- IF 边审边改来源 THEN 判不合格：审查与修改分开。
- IF 用「AI 味/不够电影感」当 finding THEN 判不合格：补证据与修订结果。
- IF 缺输入仍下确定结论 THEN 判不合格：给 `PROVISIONAL`。
- IF 审查文件复制整段私有输入 THEN 判不合格：只留最小证据。
