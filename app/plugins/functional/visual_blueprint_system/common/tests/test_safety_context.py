"""低质量模式扫描器的语境豁免测试（误报 vs 真问题）

- "blurry background, sharp focus"（标准景深写法）→ 不算低质量命中
- "the face is blurry"（真问题）→ 仍然命中
- 中文 "背景虚化" → 不命中；"五官虚化" → 命中
"""

import sys
from pathlib import Path

_REPO = Path(__file__).resolve().parents[4]
for _p in (_REPO, _REPO / "app" / "plugins", _REPO / "app" / "backend"):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

from app.plugins.functional.visual_blueprint_system.common.safety import scan_prompt  # noqa: E402


def test_blurry_background_is_not_flagged():
    r = scan_prompt("1girl, portrait, blurry background, sharp focus, depth of field")
    assert r["status"] == "pass"
    assert r["hits"] == []


def test_blurred_foreground_is_not_flagged():
    r = scan_prompt("two girls, blurred foreground, both in focus")
    assert r["status"] == "pass"


def test_chinese_background_blur_is_not_flagged():
    r = scan_prompt("一名成年女性，背景虚化，人物清晰")
    assert r["status"] == "pass"


def test_real_blur_problem_still_flagged():
    r = scan_prompt("1girl, blurry face, lowres")
    assert r["status"] == "warn"
    assert any("blur" in h for h in r["hits"])


def test_real_chinese_blur_problem_still_flagged():
    r = scan_prompt("一名成年女性，五官虚化看不清")
    assert r["status"] == "warn"


def test_hidden_is_still_flagged():
    r = scan_prompt("1girl, hidden face, dark room")
    assert r["status"] == "warn"
