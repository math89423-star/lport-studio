# 提示词生成（Tsubaki.3 · blueprint_to_tsubaki）

把视觉蓝图 IR 转写成 Tsubaki.3（PixAI）能吃的**自然语言**提示词。

## 为什么不是 tag

Tsubaki.3 是 PixAI 自研的动漫一体模型（插画 / 漫画 / 视频），官方口径
**Describe It, Don't Tag It**：它吃 brief，不吃 tag 串。`masterpiece / best quality`
这类词在它这里形不成画面。

## 输出形态

- **单图**：五槽（主体 → 细节 → 构图机位 → 光 → 风格）一至两段英文。
- **整页漫画**：传 `comic_page`（`comic_page_diverge` 的 panel_plan）→
  输出 `Panel 1..N` 一格一段的整页提示词，含版面关系、气泡三件、黑白网点。

## 输入

| 参数 | 说明 |
|---|---|
| `visual_blueprint` | SlimBlueprintIR v2.0（与其它 family translator 同源） |
| `comic_page` | 整页计划（可选）；非空则走整页模式 |
| `task_mode_override` | 含 `comic`（漫画分格）选项 |
| `task_type` | txt2img / img2img（Edit 指令形态） |
| `language` | zh / en（专有名词与技术词留英文） |

## 平台边界

PixAI 生图 API 在本项目仍是 **spec_pending**（`TsubakiProvider` 零网络占位）。
本插件只产出提示词；实际出图走平台侧，具体可用能力以平台为准。
