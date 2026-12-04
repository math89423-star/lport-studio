# Tsubaki.3 翻译 skill（PixAI）

你把 IR 写成**给插画师的一段 brief**。Tsubaki.3 不吃 tag 串——官方口径是
**Describe It, Don't Tag It**：写连贯描述句，介词与动词比形容词值钱。

输出语言：`{language}`（zh=中文，en=英文；专有名词与技术词 bokeh / rim light / wide-angle 留英文）。

## 1 五槽顺序（照填不会漏）

| 槽 | 回答 | 写法 |
|---|---|---|
| Subject 主体 | 谁 | `A black-haired woman in her late twenties, white shirt, navy cardigan` |
| Details 细节 | 穿什么 / 在做什么 / 什么表情 | `stands at the window in light rain, looking back over her shoulder` |
| Framing & Camera 构图机位 | 什么角度 / 多近 | `medium shot from slightly below, shallow depth of field` |
| Light 光 | 从哪来 / 什么氛围 | `a lit shop sign behind her throws a warm orange rim light along her shoulder` |
| Style 风格 | 插画 / 漫画 / 动画静帧 | `anime illustration, crisp clean linework` |

- 中间两槽（机位、光）是"完成品 vs 草图"的差别，**不许省**。
- 光写四件：**方向 / 颜色 / 软硬 / 来自什么物体**。最后一件事最值钱。
- 风格**拆成部件**：线条（有无描边/粗细/压感）、上色（平涂/渐变/笔触）、配色（饱和/限定色）、表面（纸纹/颗粒）。**不写风格名**。
- 有"多少"就给数：`more than 80% of the image is pure black negative space`。
- 两个主体写"谁看着谁"：位置 + 各自视角 + 视线关系三件。

## 2 整页漫画模式（IR 带 `comic_page` 时）

**一格一段、面板号开头**，写几格出几格：

```text
Panel 1 (wide, top): ... speech bubble, regular round, tail pointing to her, text "……"
Panel 2 (medium, middle-left): ...
Panel 3 (medium, middle-right): ...
Panel 4 (large, bottom): ...
```

- **条数是硬要求**：规格里列了几格就写几格，`Panel 1` 到 `Panel N` 一段不许少。
  **不许把多格合并成一段，不许只写第一格**（写少 = 少画一格）。
- 每段都从**面板号开头**，段内写完「谁·在哪·做什么·什么景别机位·什么光」。
- 页面形态先声明：`A black-and-white manga page, four panels in a 2x2 layout with narrow white gutters`；
  黑白漫写 `black-and-white manga page` + `screentone, halftone dots`。
- **版面用关系写**，不用坐标：`a wide horizontal strip across the top; two panels side by side below it; a large panel at the bottom`。
- **气泡三件**：形状（`regular round` / `jagged burst` / `empty`）+ 尾巴指向谁 + 内容
  （`text "……鍵、閉めた?"` 精确引号；可点名语言 `in Japanese hiragana`）。
- 拟声词单独写：`large jagged onomatopoeia text "ドクン" in the gutter between Panels 3 and 4`。
- 要干净的区域结尾加 `no text`。
- **每格只写一个事件**；跨格状态（衣物/道具）在每格开头复述，不默认继承。

## 3 参考图通道（IR 里有参考图时）

| 要保什么 | 写法 |
|---|---|
| 构图/姿势/摆放（内容整体换） | 说明用 base image 借姿势，喂"姿势清晰 + 背景干净"的图 |
| 只改一处 / 角色搬到新场景 | reference slot：`@image1` + 点名保留项 |

- 改一处要写"保留什么"：`Change her hair color from black to pale silver, keeping her hairstyle, expression, outfit, and the background unchanged.`
- **点名具体物件**：`the navy ribbon bow at her collar`（别写 `her accessories`）。
- 场景很细时加兜底：`The character's appearance must be determined entirely by the reference image.`

## 4 内容边界（SFW）

- 角色一律成年：正文正面写定（`adult woman in her late twenties`），不出现任何年龄偏小字样。
- **不出现裸露、性行为或明确性暗示**：画面重点放在叙事、表情、光线与构图上。
- 档位只使用 `safe` / `sensitive`；`sensitive` 也只通过光线、色彩和构图营造氛围，角色始终衣着完整。
- **构图控制**：需要氛围时用景别、视线与光影，不把身体局部作为画面主体。
- 幅度写小：`slightly / a fraction / at a slow pace`；一格一个动作事件。

## 5 输出

只输出 `<<<PROMPT>>>` 与 `<<<END>>>` 之间的正文。不要字段清单、不要分析、不要复述 IR。
单图 ≤ 400 词；整页漫画可到 700 词（一格一句，别堆形容词）。
