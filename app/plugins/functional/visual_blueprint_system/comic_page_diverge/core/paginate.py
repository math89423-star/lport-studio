"""漫画拼版 — 逐格 PNG → 一页（纯 PIL，无审核、无网络）

用法（库）:
    from ...core.paginate import render_page, TEMPLATES
    render_page(["p1.png", "p2.png", "p3.png", "p4.png"], "stack_4", "page.png")

用法（CLI）:
    python -m ...core.paginate --template stack_4 --out page.png \\
        --images p1.png p2.png p3.png p4.png

模板（与 comic_page_diverge 的 plan.layout 对齐）:
    single    1 格整页
    grid_1x2  上下 2 格
    grid_2x2  2×2
    grid_2x3  2 列 × 3 行
    stack_4   上宽 + 中二 + 下条（一页四格的安全节奏）
    strip_4   4 条横格

格与格之间只留 gutter，外圈留 margin；图按 cover 裁切（不变形）。
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any, Dict, Iterable, List, Sequence, Tuple

from PIL import Image, ImageDraw, ImageOps

from .speech import apply_bubbles

# 分数坐标 (x, y, w, h)，相对页面内容区（已扣掉 margin）
TEMPLATES: Dict[str, List[Tuple[float, float, float, float]]] = {
    "single": [(0.0, 0.0, 1.0, 1.0)],
    "grid_1x2": [
        (0.0, 0.0, 1.0, 0.5),
        (0.0, 0.5, 1.0, 0.5),
    ],
    "grid_2x2": [
        (0.0, 0.0, 0.5, 0.5),
        (0.5, 0.0, 0.5, 0.5),
        (0.0, 0.5, 0.5, 0.5),
        (0.5, 0.5, 0.5, 0.5),
    ],
    "grid_2x3": [
        (0.0, 0.0, 0.5, 1 / 3),
        (0.5, 0.0, 0.5, 1 / 3),
        (0.0, 1 / 3, 0.5, 1 / 3),
        (0.5, 1 / 3, 0.5, 1 / 3),
        (0.0, 2 / 3, 0.5, 1 / 3),
        (0.5, 2 / 3, 0.5, 1 / 3),
    ],
    "stack_4": [
        (0.0, 0.0, 1.0, 0.38),     # 上：宽格（交代）
        (0.0, 0.38, 0.5, 0.30),    # 中左（情绪）
        (0.5, 0.38, 0.5, 0.30),    # 中右（反应）
        (0.0, 0.68, 1.0, 0.32),    # 下：大格/出血（动作）
    ],
    "strip_4": [
        (0.0, 0.0, 1.0, 0.25),
        (0.0, 0.25, 1.0, 0.25),
        (0.0, 0.5, 1.0, 0.25),
        (0.0, 0.75, 1.0, 0.25),
    ],
}

DEFAULT_SIZE = (1200, 1700)   # A4 比例，约 150dpi 的舒适档
DEFAULT_MARGIN = 40
DEFAULT_GUTTER = 12


def template_for_count(n: int) -> str:
    """按格数挑默认模板（未知格数退回 grid_2x2）。"""
    return {
        1: "single", 2: "grid_1x2", 4: "stack_4", 6: "grid_2x3",
    }.get(n, "grid_2x2")


def _rect_px(
    rect: Tuple[float, float, float, float],
    page_w: int, page_h: int, margin: int, gutter: int,
) -> Tuple[int, int, int, int]:
    fx, fy, fw, fh = rect
    cw = page_w - 2 * margin
    ch = page_h - 2 * margin
    x0 = margin + round(fx * cw)
    y0 = margin + round(fy * ch)
    x1 = margin + round((fx + fw) * cw)
    y1 = margin + round((fy + fh) * ch)
    half = gutter // 2
    return (x0 + half, y0 + half, max(x0 + half + 1, x1 - half), max(y0 + half + 1, y1 - half))


def render_page(
    panel_paths: Sequence[str | Path],
    template: str = "stack_4",
    out_path: str | Path = "page.png",
    *,
    page_size: Tuple[int, int] = DEFAULT_SIZE,
    margin: int = DEFAULT_MARGIN,
    gutter: int = DEFAULT_GUTTER,
    background: str = "white",
    panel_numbers: bool = False,
    bubbles: Optional[Sequence[Dict[str, Any]]] = None,
    font_path: str = "",
) -> str:
    """把逐格图拼成一页，返回输出路径。

    - 模板格数 < 图数：截断多余图（并打印提示）
    - 模板格数 > 图数：剩余格留白
    - 每格按 cover 裁切，不拉伸变形
    - bubbles：气泡/拟声词列表（{"panel": 1-based, "text"/"sfx", "shape",
      "tail", "position"}），在拼版后叠加
    """
    if template not in TEMPLATES:
        raise ValueError(f"未知模板 {template!r}，可用: {sorted(TEMPLATES)}")
    rects = TEMPLATES[template]
    page_w, page_h = page_size
    page = Image.new("RGB", (page_w, page_h), background)

    paths = list(panel_paths)
    if len(paths) > len(rects):
        print(f"[paginate] 模板 {template} 只有 {len(rects)} 格，忽略多余 {len(paths) - len(rects)} 张")
        paths = paths[:len(rects)]

    placed: List[Tuple[int, int, int, int]] = []
    for i, path in enumerate(paths):
        p = Path(path)
        if not p.exists():
            raise FileNotFoundError(f"panel 图不存在: {p}")
        x0, y0, x1, y1 = _rect_px(rects[i], page_w, page_h, margin, gutter)
        placed.append((x0, y0, x1, y1))
        w, h = x1 - x0, y1 - y0
        with Image.open(p) as im:
            im = ImageOps.exif_transpose(im).convert("RGB")
            fitted = ImageOps.fit(im, (w, h), method=Image.LANCZOS, centering=(0.5, 0.5))
        page.paste(fitted, (x0, y0))
        if panel_numbers:
            d = ImageDraw.Draw(page)
            d.rectangle([x0, y0, x0 + 34, y0 + 26], fill="white")
            d.text((x0 + 10, y0 + 6), str(i + 1), fill="black")

    if bubbles:
        n = apply_bubbles(page, placed, bubbles, font_path=font_path)
        print(f"[paginate] 已叠加 {n} 条气泡/拟声词")

    out = Path(out_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    if out.suffix.lower() in (".jpg", ".jpeg"):
        page.save(out, quality=95, subsampling=0)
    else:
        page.save(out)
    return str(out)


def render_from_plan(
    plan: Dict[str, Any],
    panel_paths: Iterable[str | Path],
    out_path: str | Path,
    *,
    page_index: int = 1,
    **kwargs: Any,
) -> str:
    """按 comic_page_diverge 的 panel_plan 取该页模板，用该页的格子拼版。

    panel_paths 必须按「该页第 1 格、第 2 格…」的顺序给。
    """
    pages = (plan or {}).get("pages") or []
    page = next((p for p in pages if int(p.get("page", 0)) == page_index), None)
    if page is None:
        raise ValueError(f"plan 里没有第 {page_index} 页")
    layout = page.get("layout") or template_for_count(len(page.get("panels") or []))
    return render_page(panel_paths, layout, out_path, **kwargs)


def _main() -> None:
    ap = argparse.ArgumentParser(description="漫画拼版（纯本地）")
    ap.add_argument("--images", nargs="+", required=True, help="逐格图路径（按格序）")
    ap.add_argument("--template", default="stack_4", choices=sorted(TEMPLATES))
    ap.add_argument("--out", required=True, help="输出页路径（.png/.jpg）")
    ap.add_argument("--plan", default="", help="可选：comic_page_diverge 的 panel_plan.json")
    ap.add_argument("--page", type=int, default=1, help="配合 --plan 指定第几页")
    ap.add_argument("--width", type=int, default=DEFAULT_SIZE[0])
    ap.add_argument("--height", type=int, default=DEFAULT_SIZE[1])
    ap.add_argument("--margin", type=int, default=DEFAULT_MARGIN)
    ap.add_argument("--gutter", type=int, default=DEFAULT_GUTTER)
    ap.add_argument("--numbers", action="store_true", help="角标格号（校对用）")
    ap.add_argument("--bubbles", default="", help="气泡/拟声词 JSON（panel/text/shape/tail/position）")
    ap.add_argument("--font", default="", help="CJK 字体路径（留空自动找）")
    args = ap.parse_args()

    bubbles = json.loads(Path(args.bubbles).read_text(encoding="utf-8")) if args.bubbles else None
    if args.plan:
        plan = json.loads(Path(args.plan).read_text(encoding="utf-8"))
        out = render_from_plan(
            plan, args.images, args.out, page_index=args.page,
            page_size=(args.width, args.height), margin=args.margin,
            gutter=args.gutter, panel_numbers=args.numbers,
            bubbles=bubbles, font_path=args.font,
        )
    else:
        out = render_page(
            args.images, args.template, args.out,
            page_size=(args.width, args.height), margin=args.margin,
            gutter=args.gutter, panel_numbers=args.numbers,
            bubbles=bubbles, font_path=args.font,
        )
    print(out)


if __name__ == "__main__":
    _main()
