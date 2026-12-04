# 漫画发散（comic_page_diverge）

一句话 → 一页 N 格的漫画分镜表。漫画链路的第一截。

## 输入

| 参数 | 说明 |
|---|---|
| `premise` | 剧情前提（一句话即可） |
| `characters` | 角色设定（可选；留空由模型提取） |
| `style_hint` | 画风基底（可选） |
| `page_count` | 页数 1-4 |
| `panels_per_page` | 每页格数 2-9 |
| `tier` | 内容档位：safe / sensitive |
| `reference_images` | 参考图（可选，最多 6 张，走 VLM） |

## 输出

| 字段 | 说明 |
|---|---|
| `panel_plan` | 结构化计划：`pages → panels`（格型/景别/机位/事件/台词/拟声/档位/衣物档/道具/连续性/光） |
| `panel_narratives` | 逐格叙事（`{page, panel, tier, clothing_level, narrative_text}`），可直接喂 `intent_blueprint` |
| `narrative_text` | 整页叙事（旧链路可用） |
| `comic_report` | 诊断（解析策略/格数/档位/错误） |

**逐格叙事强制附带三句**（代码拼，不指望模型自觉）：内容档位 + 衣物档 + 画风基底。
少了它们，IR 就丢约束——实测「分镜档位与逐格提示词不一致」。

## 编排层扇出

```python
from ...comic_page_diverge.plugin import expand_page_to_panel_tasks
tasks = expand_page_to_panel_tasks(plan, page_index=1)
```

每项包含下游要用的全部东西：

| 字段 | 用途 |
|---|---|
| `narrative_text` | 逐格叙事 → `intent_blueprint` |
| `ir_meta` | 写进 IR meta 的约定键（`task_mode=comic` + `comic_tier` + `comic_clothing_level` + `comic_style_base`） |
| `engine_hint.size` | 建议画幅（横/竖按格型） |
| `bubble` | 气泡/拟声词规格（喂 `core/speech.py` 或 `paginate --bubbles`） |

`ir_meta` 这套约定键是**翻译器读水位的地方**：`family_translator_base` 检测到
`meta.comic_tier` 就注入「## 本格水位」段（必写水位 tag / 遮挡三件套 / 取景裁切 /
画风），档位定义集中在 `common/comic_tiers.py`（**单一权威**，改水位只改那一个文件）。

## 拼版与加字

`core/paginate.py` 把逐格图拼成一页，`core/speech.py` 画气泡与拟声词
（纯 PIL、本地、无网络）：

```bash
python -m functional.visual_blueprint_system.comic_page_diverge.core.paginate \
  --plan plan.json --page 1 --out page.png \
  --images p1.png p2.png p3.png p4.png \
  --bubbles bubbles.json
```

模板：`single` / `grid_1x2` / `grid_2x2` / `grid_2x3` / `stack_4` / `strip_4`。
plan 的 `pages[].layout` 用的就是这套模板名，逐格出图后可直接拼。

气泡三件（与 Tsubaki 提示词口径一致）：形状 `round`/`burst`/`empty` +
尾巴 `left`/`right`/`down`/`none` + 内容。拟声词用 `{"panel": n, "sfx": "唰"}`。

字体：自动找系统 CJK 字体（Noto Serif/Sans CJK、文泉驿等），没有则退回默认字体。

## 链路上的位置

```
comic_page_diverge（本节点）
  → expand_page_to_panel_tasks（扇出）
  → 逐格: intent_blueprint（task_mode=comic + 档位 meta）
  → 逐格: blueprint_to_novelai（tag 两层） / 整页: blueprint_to_tsubaki（Panel 1..N）
  → 逐格出图 → core/paginate.py 拼版 → core/speech.py 加气泡
```
