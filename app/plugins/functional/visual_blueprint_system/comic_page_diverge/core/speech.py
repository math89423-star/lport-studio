"""漫画气泡与拟声词渲染（纯 PIL，本地无网络）

气泡三件（与 Tsubaki 提示词里的口径一致）：
- 形状：round（圆角框）/ burst（尖角爆音框）/ empty（空框，只画框不写字）
- 尾巴：left / right / down / none（指向说话的人）
- 内容：text（台词）

拟声词（sfx）：不加框，粗描边字，浮在画面上。

字体：优先用系统 CJK 字体（Noto Serif CJK / WQY / 思源等），
找不到就退回 PIL 默认字体（中文会缺字，届时不静默出错——由调用方看日志）。
"""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

from PIL import Image, ImageDraw, ImageFont

_logger = logging.getLogger(__name__)

# 候选 CJK 字体（按优先级）
_CJK_FONT_CANDIDATES = (
    "/usr/share/fonts/opentype/noto/NotoSerifCJK-Bold.ttc",
    "/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc",
    "/usr/share/fonts/truetype/wqy/wqy-zenhei.ttc",
    "/usr/share/fonts/opentype/noto/NotoSerifCJK-Regular.ttc",
    "/usr/share/fonts/truetype/arphic/uming.ttc",
)


def find_cjk_font(explicit: str = "") -> Optional[str]:
    """找一个可用的 CJK 字体路径（找不到返回 None）。"""
    if explicit and Path(explicit).exists():
        return explicit
    for p in _CJK_FONT_CANDIDATES:
        if Path(p).exists():
            return p
    return None


# 气泡形状枚举（编排层生成气泡规格时用同一套）
SFX_SHAPES = ("round", "burst", "empty")
BUBBLE_TAILS = ("left", "right", "down", "none")

_font_cache: Dict[Tuple[str, int], Any] = {}


def load_font(size: int, font_path: str = "") -> Any:
    """按字号取字体（带缓存）。"""
    path = find_cjk_font(font_path)
    if not path:
        return ImageFont.load_default()
    key = (path, size)
    if key not in _font_cache:
        try:
            _font_cache[key] = ImageFont.truetype(path, size)
        except Exception as e:  # 字体坏了不该毁掉整页
            _logger.warning("[speech] 字体加载失败 %s: %s", path, e)
            _font_cache[key] = ImageFont.load_default()
    return _font_cache[key]


def _wrap_text(draw: ImageDraw.ImageDraw, text: str, font: Any, max_w: int) -> List[str]:
    """按像素宽折行（CJK 逐字断，拉丁按词断）。"""
    lines: List[str] = []
    for raw_line in str(text).split("\n"):
        cur = ""
        for ch in raw_line:
            trial = cur + ch
            if draw.textlength(trial, font=font) <= max_w or not cur:
                cur = trial
            else:
                lines.append(cur)
                cur = ch
        lines.append(cur)
    return lines


def _burst_polygon(rect: Tuple[int, int, int, int], spikes: int = 12,
                   depth: float = 0.14) -> List[Tuple[int, int]]:
    """尖角爆音框：矩形边缘交替内外点。"""
    x0, y0, x1, y1 = rect
    cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
    pts: List[Tuple[int, int]] = []
    corners = [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]
    per = max(2, spikes // 4)
    for i in range(4):
        ax, ay = corners[i]
        bx, by = corners[(i + 1) % 4]
        for k in range(per):
            t1 = k / per
            t2 = (k + 0.5) / per
            t3 = (k + 1) / per
            pts.append((int(ax + (bx - ax) * t1), int(ay + (by - ay) * t1)))
            mx = ax + (bx - ax) * t2
            my = ay + (by - ay) * t2
            d = depth * min(x1 - x0, y1 - y0)
            pts.append((int(mx + (cx - mx) * d * 2), int(my + (cy - my) * d * 2)))
            pts.append((int(ax + (bx - ax) * t3), int(ay + (by - ay) * t3)))
    return pts


def draw_speech_bubble(
    page: Image.Image,
    rect: Tuple[int, int, int, int],
    text: str = "",
    *,
    shape: str = "round",
    tail: str = "none",
    font_path: str = "",
    max_ratio: float = 0.55,
    margin: int = 10,
) -> Tuple[int, int, int, int]:
    """在指定区域画一个气泡，返回气泡实际占用的矩形。

    shape: round / burst / empty
    tail:  left / right / down / none
    """
    draw = ImageDraw.Draw(page)
    x0, y0, x1, y1 = rect
    w, h = x1 - x0, y1 - y0
    # 气泡最多占格宽的 max_ratio（其余留给画面）
    max_w = int(min(w * max_ratio, max(80, w - 2 * margin)))
    max_h = int(min(h * 0.42, max(50, h - 2 * margin)))

    # **先量文字再定框**：框贴着文字收紧，不占满整格
    size = max(12, int(min(h * 0.16, 44)))
    inner_w = max(20, max_w - 2 * margin)
    while size > 10:
        font = load_font(size, font_path)
        lines = _wrap_text(draw, text, font, inner_w)
        line_h = int(size * 1.25)
        if len(lines) * line_h <= max_h - 2 * margin:
            break
        size -= 2
    font = load_font(size, font_path)
    lines = _wrap_text(draw, text, font, inner_w) if text else []
    line_h = int(size * 1.25)
    text_w = int(max((draw.textlength(ln, font=font) for ln in lines), default=0))
    text_h = len(lines) * line_h
    pad = max(8, int(size * 0.45))
    box_w = int(min(max_w, text_w + 2 * pad))
    box_h = int(min(max_h, text_h + 2 * pad))

    # 位置：默认左上；tail 决定尾巴方向，气泡本体往反方向让
    if tail == "left":
        bx0, bx1 = x0 + margin, x0 + margin + box_w
    elif tail == "right":
        bx0, bx1 = x1 - margin - box_w, x1 - margin
    elif tail == "down":
        bx0, bx1 = x0 + margin, x0 + margin + box_w
    else:
        bx0, bx1 = x0 + margin, x0 + margin + box_w
    by0, by1 = y0 + margin, y0 + margin + box_h

    bubble_rect = (bx0, by0, bx1, by1)
    outline = (20, 20, 20)
    fill = (255, 255, 255) if shape != "empty" else None

    if shape == "burst":
        poly = _burst_polygon(bubble_rect)
        if fill:
            draw.polygon(poly, fill=fill, outline=outline)
        else:
            draw.polygon(poly, fill=(255, 255, 255), outline=outline)
    else:
        if fill:
            draw.rounded_rectangle(bubble_rect, radius=min(18, box_h // 4),
                                   fill=fill, outline=outline, width=2)
        else:
            draw.rounded_rectangle(bubble_rect, radius=min(18, box_h // 4),
                                   outline=outline, width=2)

    # 尾巴（小三角，指向说话的人）
    if tail == "left":
        tri = [(bx0, by1 - 12), (bx0, by1 + 14), (bx0 + 22, by1 - 4)]
    elif tail == "right":
        tri = [(bx1, by1 - 12), (bx1, by1 + 14), (bx1 - 22, by1 - 4)]
    elif tail == "down":
        tri = [(bx0 + 16, by1), (bx0 + 40, by1), (bx0 + 24, by1 + 16)]
    else:
        tri = []
    if tri:
        draw.polygon(tri, fill=fill or (255, 255, 255), outline=outline)

    # 文字（框已按文字收紧，这里居中排版）
    if lines:
        inner_w = (bx1 - bx0) - 2 * pad
        inner_h = (by1 - by0) - 2 * pad
        ty = by0 + max(pad, (inner_h - text_h) // 2)
        for ln in lines:
            tw = draw.textlength(ln, font=font)
            draw.text((bx0 + (inner_w - tw) / 2, ty), ln, fill=(15, 15, 15), font=font)
            ty += line_h
    return bubble_rect


def draw_sfx(
    page: Image.Image,
    rect: Tuple[int, int, int, int],
    text: str,
    *,
    position: str = "bottom-left",
    font_path: str = "",
    ratio: float = 0.12,
) -> Tuple[int, int, int, int]:
    """画拟声词（无框、粗描边字）。"""
    draw = ImageDraw.Draw(page)
    x0, y0, x1, y1 = rect
    w, h = x1 - x0, y1 - y0
    size = max(14, int(min(w, h) * ratio))
    font = load_font(size, font_path)
    tw = int(draw.textlength(text, font=font))
    th = int(size * 1.2)
    if position == "bottom-left":
        px, py = x0 + 8, y1 - th - 8
    elif position == "bottom-right":
        px, py = x1 - tw - 8, y1 - th - 8
    elif position == "top-right":
        px, py = x1 - tw - 8, y0 + 8
    else:
        px, py = x0 + 8, y0 + 8
    # 描边（先描后填）
    for dx, dy in ((-2, 0), (2, 0), (0, -2), (0, 2), (-1, -1), (1, -1), (-1, 1), (1, 1)):
        draw.text((px + dx, py + dy), text, fill=(255, 255, 255), font=font)
    draw.text((px, py), text, fill=(15, 15, 15), font=font)
    return (px, py, px + tw, py + th)


def apply_bubbles(
    page: Image.Image,
    panel_rects: Sequence[Tuple[int, int, int, int]],
    bubbles: Sequence[Dict[str, Any]],
    *,
    font_path: str = "",
) -> int:
    """把气泡/拟声词画到页上（panel 为 1-based 序号）。返回绘制条数。"""
    count = 0
    for b in bubbles or []:
        idx = int(b.get("panel", 0)) - 1
        if idx < 0 or idx >= len(panel_rects):
            _logger.warning("[speech] 气泡的 panel=%s 越界，跳过", b.get("panel"))
            continue
        rect = panel_rects[idx]
        if b.get("sfx"):
            draw_sfx(page, rect, str(b["sfx"]),
                     position=str(b.get("position") or "bottom-left"),
                     font_path=font_path)
        else:
            draw_speech_bubble(
                page, rect, str(b.get("text") or ""),
                shape=str(b.get("shape") or "round"),
                tail=str(b.get("tail") or "none"),
                font_path=font_path,
            )
        count += 1
    return count
