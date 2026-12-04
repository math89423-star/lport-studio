"""分角色提示词（NovelAI V4+）解析与拼接测试 — blueprint_to_novelai

覆盖：
- <<<CHAR>>> 块解析（顺序 = 画面顺序）
- 老格式（无 CHAR 块）→ 行为与旧版完全一致
- 扁平拼接：人数 tag 留在 base、角色块插在人数之后
"""

import sys
from pathlib import Path

import pytest

# 全限定包路径（app.plugins.functional.common 与 visual_blueprint_system.common
# 同名，用相对/裸包名会在整目录收集时撞车）
_REPO = Path(__file__).resolve().parents[4]
if str(_REPO) not in sys.path:
    sys.path.insert(0, str(_REPO))

from app.plugins.functional.visual_blueprint_system.common.char_prompts import (  # noqa: E402
    char_blocks_match_count,
    compose_flat_prompt,
    count_tag_characters,
    extract_character_blocks,
    extract_character_prompts,
)


def _raw(base: str, *chars: str) -> str:
    parts = [f"<<<PROMPT>>>\n{base}\n<<<END>>>"]
    for c in chars:
        parts.append(f"<<<CHAR>>>\n{c}\n<<<ENDCHAR>>>")
    return "\n".join(parts)


def test_extract_single_character_block():
    raw = _raw("masterpiece, 1girl, indoor", "girl, long black hair, amber eyes")
    assert extract_character_prompts(raw) == ["girl, long black hair, amber eyes"]


def test_extract_multiple_blocks_keeps_order():
    raw = _raw(
        "masterpiece, 2girls, rooftop",
        "girl, blonde hair, source#holding hands",
        "girl, black hair, target#holding hands",
    )
    assert extract_character_prompts(raw) == [
        "girl, blonde hair, source#holding hands",
        "girl, black hair, target#holding hands",
    ]


def test_extract_returns_empty_for_legacy_format():
    """老格式（没有 CHAR 块）→ 解析结果为空，走扁平模式，行为与旧版一致。"""
    raw = "<<<PROMPT>>>\nmasterpiece, 1girl, long black hair, indoor\n<<<END>>>"
    assert extract_character_prompts(raw) == []
    base = "masterpiece, 1girl, long black hair, indoor"
    assert compose_flat_prompt(base, []) == base


def test_extract_ignores_empty_blocks():
    raw = "<<<PROMPT>>>\nbase\n<<<END>>>\n<<<CHAR>>>\n   \n<<<ENDCHAR>>>"
    assert extract_character_prompts(raw) == []


def test_flat_compose_keeps_count_tag_and_order():
    base = "masterpiece, best quality, 1girl, indoor, window, evening, by kantoku"
    chars = ["girl, long black hair, amber eyes, sailor uniform"]
    out = compose_flat_prompt(base, chars)
    assert "1girl" in out
    assert out.index("1girl") < out.index("long black hair") < out.index("indoor")
    assert out.endswith("by kantoku")


def test_flat_compose_multi_character():
    base = "masterpiece, 2girls, side-by-side, rooftop, night"
    chars = [
        "girl, blonde hair, blue eyes, source#holding hands",
        "girl, black hair, red eyes, target#holding hands",
    ]
    out = compose_flat_prompt(base, chars)
    tags = [t.strip() for t in out.split(",")]
    assert tags.count("2girls") == 1
    assert tags.count("girl") == 2
    assert out.index("source#holding hands") < out.index("target#holding hands")
    assert out.index("target#holding hands") < out.index("rooftop")


def test_no_duplication_between_layers():
    """两层不许重叠：角色专属 tag 只在 CHAR 块里，base 里不能有。"""
    base = "masterpiece, 1girl, indoor, window"
    chars = ["girl, long black hair, amber eyes"]
    out = compose_flat_prompt(base, chars)
    assert out.count("long black hair") == 1
    assert out.count("amber eyes") == 1


# ── 结构化块（NEG / POS）─────────────────────────────────────────────

def test_block_with_neg_and_pos():
    raw = (
        "<<<PROMPT>>>\nmasterpiece, 1girl, 1boy, rooftop\n<<<END>>>\n"
        "<<<CHAR>>>\ngirl, blonde hair, smile\n"
        "<<<NEG>>>\nbad anatomy, black hair\n<<<ENDNEG>>>\n"
        "<<<POS x=0.3 y=0.5>>>\n<<<ENDCHAR>>>"
    )
    blocks = extract_character_blocks(raw)
    assert len(blocks) == 1
    assert blocks[0]["prompt"] == "girl, blonde hair, smile"
    assert blocks[0]["negative"] == "bad anatomy, black hair"
    assert blocks[0]["position"] == {"x": 0.3, "y": 0.5}
    # 老接口只回正文，子标记必须被剥干净
    assert extract_character_prompts(raw) == ["girl, blonde hair, smile"]


def test_plain_block_has_empty_neg_and_none_pos():
    """老格式纯正文块 → negative 空串、position None（后端照单全收，行为不变）。"""
    raw = _raw("masterpiece, 1girl, indoor", "girl, long black hair")
    blocks = extract_character_blocks(raw)
    assert blocks == [{"prompt": "girl, long black hair", "negative": "", "position": None}]


def test_invalid_pos_is_dropped():
    raw = (
        "<<<PROMPT>>>\nmasterpiece, 1girl, indoor\n<<<END>>>\n"
        "<<<CHAR>>>\ngirl, smile\n<<<POS x=2.5 y=-1>>>\n<<<ENDCHAR>>>"
    )
    blocks = extract_character_blocks(raw)
    assert blocks[0]["position"] is None
    assert blocks[0]["prompt"] == "girl, smile"


def test_count_tags_sum_for_mixed_duo():
    """男女双人 `1girl, 1boy` 按加总算 2 人；solo 只在无数字 tag 时兜底。"""
    assert count_tag_characters("1girl, 1boy") == 2
    assert count_tag_characters("2girls, solo") == 2
    assert count_tag_characters("solo") == 1
    assert count_tag_characters("2girls") == 2


def test_match_count_and_flat_compose_accept_dict_blocks():
    base = "masterpiece, 1girl, 1boy, rooftop, night"
    chars = [
        {"prompt": "girl, blonde hair, smile", "negative": "bad anatomy", "position": {"x": 0.3, "y": 0.5}},
        {"prompt": "boy, male torso, hands gripping", "negative": "", "position": None},
    ]
    assert char_blocks_match_count(base, chars)
    assert not char_blocks_match_count(base, chars[:1])
    out = compose_flat_prompt(base, chars)
    assert "blonde hair" in out and "male torso" in out
    assert "bad anatomy" not in out  # 负向不进扁平正文
