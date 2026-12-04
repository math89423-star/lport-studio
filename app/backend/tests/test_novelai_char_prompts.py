"""NovelAI V4+ 分角色提示词（Multi-Character Prompting）单元测试

覆盖三层：
  1. 线格式核心（src.core.novelai_char_prompts）
  2. 确定性翻译器的维度切分（character/outfit/expression/pose → 角色块）
  3. 云端 provider 的请求体组装（char_captions / characterPrompts / use_coords）

「画面层 + 角色层 → 单条扁平提示词」的拼接在翻译层（插件侧 common/char_prompts.py），
它的用例在 app/plugins/.../blueprint_to_novelai/tests/test_char_prompts.py。

官方口径来源：https://docs.novelai.net/en/image/multiplecharacters/
"""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src.core.novelai_char_prompts import (  # noqa: E402
    build_char_caption_blocks,
    build_character_prompts_field,
    max_characters,
    normalize_char_caption,
    strip_solo,
)

V45 = "nai-diffusion-4-5-full"
V5 = "nai-diffusion-5-full"


# ── 1. 线格式核心 ───────────────────────────────────────────────────────────

def test_char_caption_drops_count_and_solo():
    """角色块里人数 tag 要转成不带数字的类型词，solo 要去掉。"""
    assert normalize_char_caption("1girl, solo, long black hair") == "girl, long black hair"
    assert normalize_char_caption("2boys, short hair") == "boy, short hair"
    assert normalize_char_caption("3others, hat") == "other, hat"


def test_strip_solo():
    assert strip_solo("masterpiece, 2girls, solo, rooftop") == "masterpiece, 2girls, rooftop"


def test_char_caption_blocks_are_one_to_one_with_negatives():
    """正向/负向角色块必须 1:1（官方要求），负向缺失时给空串。"""
    pos, neg, coords, chars = build_char_caption_blocks([
        {"prompt": "girl, a", "negative": "blurry"},
        {"prompt": "girl, b"},
    ], V45)
    assert len(pos) == len(neg) == 2
    assert neg[0]["char_caption"] == "blurry"
    assert neg[1]["char_caption"] == ""
    assert coords is False  # 没显式给位置 → 让模型自己选
    assert all(c["centers"] == [{"x": 0.5, "y": 0.5}] for c in pos)


def test_use_coords_only_when_position_given():
    pos, neg, coords, _ = build_char_caption_blocks([
        {"prompt": "girl, a", "position": {"x": 0.3, "y": 0.7}},
    ], V45)
    assert coords is True
    assert pos[0]["centers"] == [{"x": 0.3, "y": 0.7}]


def test_v4_position_snaps_to_5x5_grid():
    """V4/V4.5 的位置只认 5x5 网格。"""
    pos, _, _, _ = build_char_caption_blocks([
        {"prompt": "girl, a", "position": {"x": 0.44, "y": 0.62}},
    ], V45)
    assert pos[0]["centers"] == [{"x": 0.5, "y": 0.7}]


def test_v5_position_keeps_continuous_coords():
    pos, _, _, _ = build_char_caption_blocks([
        {"prompt": "girl, a", "position": {"x": 0.44, "y": 0.62}},
    ], V5)
    assert pos[0]["centers"] == [{"x": 0.44, "y": 0.62}]


def test_max_characters_per_model_family():
    assert max_characters(V45) == 6
    assert max_characters(V5) == 22
    _, _, _, chars = build_char_caption_blocks(
        [{"prompt": f"girl, c{i}"} for i in range(10)], V45)
    assert len(chars) == 6


def test_character_prompts_compat_field_shape():
    """兼容字段形状对齐官方前端：{prompt, uc, center, enabled}。"""
    field = build_character_prompts_field([
        {"prompt": "girl, a", "negative": "blurry", "position": {"x": 0.3, "y": 0.3}},
    ], V45)
    assert field == [{"prompt": "girl, a", "uc": "blurry",
                      "center": {"x": 0.3, "y": 0.3}, "enabled": True}]


def test_accepts_nai_native_field_names():
    """也吃 NAI 原生字段名（char_caption / uc / center）。"""
    pos, neg, _, _ = build_char_caption_blocks([
        {"char_caption": "girl, a", "uc": "blurry", "center": {"x": 0.7, "y": 0.7}},
    ], V45)
    assert pos[0]["char_caption"] == "girl, a"
    assert neg[0]["char_caption"] == "blurry"
    assert pos[0]["centers"] == [{"x": 0.7, "y": 0.7}]


def test_accepts_newline_separated_text():
    """模板面板是文本域（一行一个角色）→ 字符串按行拆。"""
    pos, neg, _, _ = build_char_caption_blocks(
        "girl, silver hair, white shirt\n\ngirl, black hair, navy coat", V45)
    assert len(pos) == 2
    assert pos[0]["char_caption"] == "girl, silver hair, white shirt"
    assert pos[1]["char_caption"] == "girl, black hair, navy coat"
    assert len(neg) == 2


# ── 2. 确定性翻译器的维度切分 ────────────────────────────────────────────────

def _intent():
    return {
        "dimensions": {
            "entity_count": {"values": {"count": 1}},
            "character": {"values": {
                "identity": {"display_name": "spark"},
                "appearance": {"hair": {"color": "black", "length": "long"},
                               "eyes": {"color": "amber"}},
                "expression": {"primary": "smile"},
            }},
            "outfit": {"values": {"primary": {"garment_semantic": "sailor uniform"}}},
            "pose": {"values": {"primary_action": "looking back"}},
            "composition": {"values": {"framing": "upper body"}},
            "scene": {"values": {"location_semantic": "indoors"}},
            "lighting": {"values": {"time_semantic": "evening"}},
            "style": {"values": {"art_style": "anime"}},
        }
    }


def test_translator_splits_base_and_character():
    NovelAITranslator = pytest.importorskip("src.services.ai.copilot.translator.novelai_translator").NovelAITranslator
    out = NovelAITranslator().translate(_intent())

    flat = out["positive_prompt"]
    base = out["base_prompt"]
    chars = out["character_prompts"]

    # 扁平主输出保持不变（旧链路零影响）
    assert flat.startswith("masterpiece, best quality, very aesthetic, absurdres")
    assert "1girl" in flat
    assert "black hair" in flat and "sailor uniform" in flat

    # base 只留画面层：质量栈 + 人数 + 场景 + 光影 + 风格
    assert "1girl" in base
    assert "indoors" in base and "evening" in base
    assert "black hair" not in base
    assert "sailor uniform" not in base

    # 角色块只留角色层：类型词 + 身份 + 外观 + 服装 + 表情 + 姿态
    assert len(chars) == 1
    cap = chars[0]["prompt"]
    assert cap.startswith("girl,")
    assert "spark" in cap and "black hair" in cap and "sailor uniform" in cap
    assert "indoors" not in cap and "masterpiece" not in cap


def test_translator_flat_output_is_unchanged_by_split():
    """分角色是**附加**能力：扁平 positive_prompt 必须与旧版逐字一致。"""
    NovelAITranslator = pytest.importorskip("src.services.ai.copilot.translator.novelai_translator").NovelAITranslator
    out = NovelAITranslator().translate(_intent())
    flat = out["positive_prompt"]
    # 旧版顺序：质量栈 → 人数 → 角色 → 服装 → 表情 → 姿态 → 构图 → 场景 → 光影 → 风格
    order = ["masterpiece", "1girl", "spark", "black hair", "sailor uniform",
             "smile", "looking back", "upper body", "indoors", "evening", "anime"]
    idx = [flat.index(t) for t in order]
    assert idx == sorted(idx), f"扁平顺序被改动了: {flat}"


# ── 3. 云端 provider 的请求体组装 ────────────────────────────────────────────

class _Cfg:
    api_key = "k"
    base_url = "https://image.novelai.net"
    model_name = V45


def _captured_payload(monkeypatch, payload_in, model=V45):
    """跑一次 provider.execute，把真正发出去的 body 抓出来。"""
    from src.infrastructure.adapters.engine.providers import novelai_provider as np

    captured = {}

    class _Resp:
        status_code = 200
        content = b"\x89PNG\r\n\x1a\nfake"

    class _Client:
        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def post(self, url, headers=None, json=None, **kw):
            captured["url"] = url
            captured["body"] = json
            return _Resp()

    monkeypatch.setattr(np, "create_sync_client", lambda **kw: _Client())
    provider = np.NovelAIProvider()
    payload = dict(payload_in)
    payload["model"] = model
    provider.execute(payload, _Cfg(), timeout=10)
    return captured["body"]


def test_provider_emits_char_captions_when_both_parts_given(monkeypatch):
    body = _captured_payload(monkeypatch, {
        "prompt": "masterpiece, 1girl, indoor",
        "base_prompt": "masterpiece, 1girl, indoor, window",
        "character_prompts": [{"prompt": "girl, long black hair, amber eyes"}],
        "size": "832x1216", "steps": 20, "scale": 5.0, "seed": 42,
    })
    params = body["parameters"]
    cap = params["v4_prompt"]["caption"]
    assert len(cap["char_captions"]) == 1
    assert cap["char_captions"][0]["char_caption"] == "girl, long black hair, amber eyes"
    # base_caption 是画面层（质量后缀照旧追加），不含角色 tag
    assert "long black hair" not in cap["base_caption"]
    assert "1girl" in cap["base_caption"]
    # 负向角色块 1:1
    assert len(params["v4_negative_prompt"]["caption"]["char_captions"]) == 1
    # 兼容字段
    assert params["characterPrompts"][0]["prompt"] == "girl, long black hair, amber eyes"
    # 没给位置 → use_coords 保持 False
    assert params["v4_prompt"]["use_coords"] is False
    assert params["use_coords"] is False


def test_provider_falls_back_to_flat_without_base_prompt(monkeypatch):
    """只有角色块没有 base → 退回扁平（不制造重复污染）。"""
    body = _captured_payload(monkeypatch, {
        "prompt": "masterpiece, 1girl, indoor",
        "character_prompts": [{"prompt": "girl, long black hair"}],
        "size": "832x1216", "steps": 20, "scale": 5.0, "seed": 42,
    })
    params = body["parameters"]
    assert params["v4_prompt"]["caption"]["char_captions"] == []
    assert params["characterPrompts"] == []
    # 退回扁平 = 原样用那条扁平提示词当 base（角色块被丢弃，不重复拼）
    assert "1girl" in params["v4_prompt"]["caption"]["base_caption"]
    assert "girl, long black hair" not in params["v4_prompt"]["caption"]["base_caption"]


def test_provider_flat_mode_unchanged_without_char_prompts(monkeypatch):
    """完全不带分角色信息时，请求体与旧版一致（零回归）。"""
    body = _captured_payload(monkeypatch, {
        "prompt": "masterpiece, 1girl, indoor",
        "size": "832x1216", "steps": 20, "scale": 5.0, "seed": 42,
    })
    params = body["parameters"]
    assert params["v4_prompt"]["caption"]["char_captions"] == []
    assert params["v4_negative_prompt"]["caption"]["char_captions"] == []
    assert params["characterPrompts"] == []
    assert params["v4_prompt"]["caption"]["base_caption"] == body["input"]


def test_provider_multi_char_strips_solo_from_base(monkeypatch):
    body = _captured_payload(monkeypatch, {
        "prompt": "masterpiece, 2girls, solo, rooftop",
        "base_prompt": "masterpiece, 2girls, solo, rooftop",
        "character_prompts": [
            {"prompt": "girl, blonde hair"},
            {"prompt": "girl, black hair"},
        ],
        "size": "832x1216", "steps": 20, "scale": 5.0, "seed": 42,
    })
    cap = body["parameters"]["v4_prompt"]["caption"]
    assert len(cap["char_captions"]) == 2
    assert "solo" not in cap["base_caption"]
    assert "2girls" in cap["base_caption"]
