"""拼版测试（纯 PIL，无网络）。

验证：
- 模板格数正确（stack_4 / grid_2x2 / strip_4 / single）
- 输出页尺寸正确、文件落盘
- 格与格之间留 gutter（白缝），不是无缝
- 图按 cover 裁切（不变形）
- render_from_plan 按 plan 的 layout 取模板
"""

import sys
from pathlib import Path

import pytest
from PIL import Image

_REPO = Path(__file__).resolve().parents[4]
for _p in (_REPO, _REPO / "app" / "plugins", _REPO / "app" / "backend"):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

from app.plugins.functional.visual_blueprint_system.comic_page_diverge.core.paginate import (  # noqa: E402
    TEMPLATES,
    render_from_plan,
    render_page,
    template_for_count,
)


def _make(path: Path, size=(300, 400), color=(200, 60, 60)) -> Path:
    img = Image.new("RGB", size, color)
    img.save(path)
    return path


@pytest.fixture()
def panels(tmp_path):
    out = []
    for i, c in enumerate([(200, 60, 60), (60, 200, 60), (60, 60, 200), (200, 200, 60)]):
        out.append(_make(tmp_path / f"p{i}.png", color=c))
    return out


def test_templates_cover_expected_layouts():
    assert set(TEMPLATES) >= {"single", "grid_1x2", "grid_2x2", "grid_2x3", "stack_4", "strip_4"}
    assert len(TEMPLATES["stack_4"]) == 4
    assert len(TEMPLATES["grid_2x2"]) == 4
    assert len(TEMPLATES["grid_2x3"]) == 6


def test_template_for_count():
    assert template_for_count(1) == "single"
    assert template_for_count(2) == "grid_1x2"
    assert template_for_count(4) == "stack_4"
    assert template_for_count(6) == "grid_2x3"
    assert template_for_count(3) == "grid_2x2"


@pytest.mark.parametrize("template", ["single", "grid_1x2", "grid_2x2", "grid_2x3", "stack_4", "strip_4"])
def test_render_page_writes_output(tmp_path, panels, template):
    out = render_page(panels, template, tmp_path / f"{template}.png",
                      page_size=(600, 800), margin=20, gutter=10)
    p = Path(out)
    assert p.exists()
    with Image.open(p) as im:
        assert im.size == (600, 800)


def test_render_page_has_gutter(tmp_path, panels):
    out = render_page(panels, "grid_2x2", tmp_path / "page.png",
                      page_size=(600, 800), margin=20, gutter=10)
    with Image.open(out) as im:
        # 水平中缝：页宽中点附近应是白（gutter）
        mid_y = 400
        px = [im.getpixel((x, mid_y)) for x in range(290, 311)]
        assert any(all(v > 240 for v in p) for p in px), "格与格之间应有白色 gutter"


def test_render_page_single_fills_page(tmp_path, panels):
    out = render_page(panels[:1], "single", tmp_path / "one.png",
                      page_size=(200, 200), margin=0, gutter=0)
    with Image.open(out) as im:
        assert im.getpixel((100, 100)) == (200, 60, 60)  # 原色（无缩放变形）


def test_render_page_covers_crop(tmp_path):
    src = _make(tmp_path / "wide.png", size=(600, 100), color=(10, 20, 30))
    out = render_page([src], "single", tmp_path / "p.png", page_size=(200, 400), margin=0, gutter=0)
    with Image.open(out) as im:
        assert im.size == (200, 400)
        assert im.getpixel((100, 200)) == (10, 20, 30)


def test_render_page_missing_file_raises(tmp_path, panels):
    with pytest.raises(FileNotFoundError):
        render_page([panels[0], tmp_path / "nope.png"], "grid_1x2", tmp_path / "x.png")


def test_render_page_unknown_template_raises(tmp_path, panels):
    with pytest.raises(ValueError):
        render_page(panels, "nope", tmp_path / "x.png")


def test_render_from_plan_uses_layout(tmp_path, panels):
    plan = {"pages": [{"page": 1, "layout": "strip_4", "panels": [{"index": i + 1} for i in range(4)]}]}
    out = render_from_plan(plan, panels, tmp_path / "plan.png", page_size=(400, 600))
    assert Path(out).exists()


def test_render_from_plan_missing_page_raises(tmp_path, panels):
    plan = {"pages": [{"page": 1, "layout": "grid_2x2", "panels": []}]}
    with pytest.raises(ValueError):
        render_from_plan(plan, panels, tmp_path / "x.png", page_index=2)


# ── 气泡/拟声词层 ────────────────────────────────────────────────────
def test_render_page_with_bubbles(tmp_path, panels):
    bubbles = [
        {"panel": 1, "text": "……你还在。", "shape": "round", "tail": "left"},
        {"panel": 2, "text": "咔哒", "shape": "empty", "tail": "none"},
        {"panel": 3, "sfx": "唰", "position": "bottom-left"},
    ]
    out = render_page(panels, "stack_4", tmp_path / "bubbled.png",
                      page_size=(600, 800), margin=20, gutter=10, bubbles=bubbles)
    p = Path(out)
    assert p.exists()
    with Image.open(p) as im:
        colors = im.convert("RGB").getcolors(maxcolors=1000000)
        # 页面上必须有黑框/文字像素（不只是纯色块 + 白缝）
        assert colors is not None and len(colors) > 3


def test_speech_bubble_draws_text(tmp_path):
    from app.plugins.functional.visual_blueprint_system.comic_page_diverge.core.speech import (
        draw_speech_bubble,
    )
    img = Image.new("RGB", (400, 300), (255, 255, 255))
    rect = (0, 0, 400, 300)
    draw_speech_bubble(img, rect, "……你还在。", shape="round", tail="left")
    px = img.load()
    dark = sum(1 for y in range(0, 300, 3) for x in range(0, 400, 3) if sum(px[x, y]) < 600)
    assert dark > 20, "气泡应有描边与文字像素"


def test_burst_bubble_does_not_crash(tmp_path):
    from app.plugins.functional.visual_blueprint_system.comic_page_diverge.core.speech import (
        draw_speech_bubble,
    )
    img = Image.new("RGB", (300, 200), (255, 255, 255))
    draw_speech_bubble(img, (0, 0, 300, 200), "ドン！", shape="burst", tail="down")
    assert img.size == (300, 200)


def test_bubble_panel_index_out_of_range_is_skipped(tmp_path, panels):
    bubbles = [{"panel": 99, "text": "越界"}]
    out = render_page(panels, "grid_2x2", tmp_path / "oob.png",
                      page_size=(400, 600), bubbles=bubbles)
    assert Path(out).exists()
