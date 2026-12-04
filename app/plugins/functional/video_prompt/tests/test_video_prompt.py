"""video_prompt 确定性逻辑测试（纯函数，无需 LLM）。"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent.parent.parent))

from functional.video_prompt.plugin import (
    build_pixai, build_h3, _norm_shot, normalize_tier, VideoPromptPlugin,
)

CHAR = {"identity": "a young adult woman", "hairstyle": "long black hair",
        "face": "amber eyes", "outfits_text": "oversized hoodie"}


def test_normalize_tier_legacy():
    assert normalize_tier("tease") == ""
    assert normalize_tier("explicit") == ""
    assert normalize_tier("sfw") == "sfw"
    assert normalize_tier("") == ""


def test_fallback_refs_become_image1():
    """手动链显式给立绘兜底时仍走 Multi-Reference（自动机永不传 fallback）。"""
    shot = _norm_shot({"id": "s1", "duty_en": "she turns slowly",
                       "duration_s": 5,
                       "fallback_refs": ["/api/images/hero.png"]}, 0)
    r = build_pixai(shot, CHAR, "sfw", "startframe", "tsubaki-video")
    assert "@image1" in r["prompt"]
    assert "character reference throughout" in r["prompt"]
    assert r["ref_mode"] == "reference"
    assert r["duration_s"] == 5


def test_startframe_keeps_keyframe():
    shot = _norm_shot({"id": "s1", "duty_en": "she turns slowly",
                       "duration_s": 5,
                       "images": [{"name": "f.png", "kind": "first"}]}, 0)
    r = build_pixai(shot, CHAR, "", "startframe", "v3.2")
    assert r["ref_mode"] == "startframe"
    assert "first frame" in r["prompt"]


def test_first_last_frames_end_on_ending():
    shot = _norm_shot({"id": "s1", "duty_en": "she lies back", "duration_s": 5,
                       "gen_mode": "i2v-first-last",
                       "images": [{"name": "f.png", "kind": "first"},
                                  {"name": "l.png", "kind": "last"}]}, 0)
    r = build_pixai(shot, CHAR, "sfw", "startframe", "tsubaki-video")
    assert r["gen_mode_eff"] == "i2v-first-last"
    assert r["ref_mode"] == "startframe"
    assert "must end exactly on @image2" in r["prompt"]
    assert "ending state reference" in r["prompt"]


def test_first_last_downgrades_when_model_has_no_last():
    shot = _norm_shot({"id": "s1", "duty_en": "she lies back", "duration_s": 5,
                       "gen_mode": "i2v-first-last",
                       "images": [{"name": "f.png", "kind": "first"},
                                  {"name": "l.png", "kind": "last"}]}, 0)
    r = build_pixai(shot, CHAR, "sfw", "startframe", "v2.7")
    assert r["gen_mode_eff"] == "i2v-first"
    assert "不支持尾帧" in r["ref_note"]


def test_t2v_drops_all_refs():
    shot = _norm_shot({"id": "s1", "duty_en": "she lies back", "duration_s": 5,
                       "gen_mode": "t2v",
                       "images": [{"name": "f.png", "kind": "first"}]}, 0)
    r = build_pixai(shot, CHAR, "sfw", "startframe", "tsubaki-video")
    assert r["gen_mode_eff"] == "t2v"
    assert r["ref_mode"] == "t2v"
    assert r["refs"] == []
    assert "@image1" not in r["prompt"]


def test_multi_ref_downgrades_on_startframe_only_model():
    shot = _norm_shot({"id": "s1", "duty_en": "she lies back", "duration_s": 5,
                       "gen_mode": "multi-ref",
                       "images": [{"name": "f.png", "kind": "first"},
                                  {"name": "r.png", "kind": "ref"}]}, 0)
    r = build_pixai(shot, CHAR, "sfw", "startframe", "v3.2")
    assert r["gen_mode_eff"] == "i2v-first"
    assert "不支持多图参考" in r["ref_note"]


def test_duration_clamped_to_model():
    shot = _norm_shot({"id": "s1", "duty_en": "she turns", "duration_s": 15}, 0)
    r = build_pixai(shot, CHAR, "", "startframe", "v3.2")
    assert r["duration_s"] == 10
    assert "[0-10s]" in r["prompt"]


def test_v27_does_not_write_camera():
    shot = _norm_shot({"id": "s1", "duty_en": "she turns", "duration_s": 5,
                       "camera": {"movement": "推"}}, 0)
    r = build_pixai(shot, CHAR, "", "startframe", "v2.7")
    assert "the camera" not in r["prompt"].lower()
    r2 = build_pixai(shot, CHAR, "", "startframe", "tsubaki-video")
    assert "the camera" in r2["prompt"].lower()


def test_h3_passthrough():
    shot = _norm_shot({"id": "s1", "duty_en": "x", "prompt": "H3 BODY",
                       "duration_s": 5}, 0)
    r = build_h3(shot, CHAR)
    assert r["prompt"] == "H3 BODY"
    assert r["engine"] == "h3"


def test_plugin_empty_shots_reports_error():
    import asyncio
    out = asyncio.run(VideoPromptPlugin().execute({"shots_json": []}, {}))
    assert out["video_prompts_json"] == []
    assert out["video_report"]["errors"]


def test_chinese_duty_falls_back_to_placeholder():
    shot = _norm_shot({"id": "s1", "duty": "流萤站在天台边缘",
                       "duration_s": 5,
                       "images": [{"name": "f.png", "kind": "first"}]}, 0)
    r = build_pixai(shot, CHAR, "sfw", "startframe", "tsubaki-video")
    assert "流萤" not in r["prompt"]
    assert "holds position" in r["prompt"].lower()
    assert "缺英文" in r["ref_note"]


def test_chinese_desc_is_dropped():
    shot = _norm_shot({"id": "s1", "duty_en": "she turns slowly", "duration_s": 5,
                       "gen_mode": "i2v-first-last",
                       "images": [{"name": "f.png", "kind": "first"},
                                  {"name": "l.png", "kind": "last",
                                   "desc": "夜风轻拂的终点状态"}]}, 0)
    r = build_pixai(shot, CHAR, "sfw", "startframe", "tsubaki-video")
    assert "夜风" not in r["prompt"]
    assert "ending state reference (see attached image)" in r["prompt"]
    assert "含中文已丢弃" in r["ref_note"]


def test_chinese_sfx_is_dropped_but_dialog_kept():
    sfx_shot = _norm_shot({"id": "s1", "duty_en": "she turns slowly",
                           "duration_s": 5, "sound": "夜风轻拂、远处城市低噪",
                           "images": [{"name": "f.png", "kind": "first"}]}, 0)
    r = build_pixai(sfx_shot, CHAR, "sfw", "startframe", "tsubaki-video")
    assert "夜风" not in r["prompt"]
    assert "quiet room tone" in r["prompt"]
    assert "SFX 含中文已丢弃" in r["ref_note"]
    dlg_shot = _norm_shot({"id": "s2", "duty_en": "she turns slowly",
                           "duration_s": 5, "sound": "流萤：夜风好安静",
                           "images": [{"name": "f.png", "kind": "first"}]}, 0)
    r2 = build_pixai(dlg_shot, CHAR, "sfw", "startframe", "tsubaki-video")
    assert "夜风好安静" in r2["prompt"]


def test_missing_first_frame_settles_to_t2v_with_note():
    """缺失就是缺失：无首帧/无参考图的镜不挂图，落纯文本并明示。"""
    shot = _norm_shot({"id": "s1", "duty_en": "she turns slowly",
                       "duration_s": 5, "gen_mode": "i2v-first"}, 0)
    r = build_pixai(shot, CHAR, "sfw", "startframe", "tsubaki-video")
    assert r["gen_mode_eff"] == "t2v"
    assert r["ref_mode"] == "t2v"
    assert r["refs"] == []
    assert "@image1" not in r["prompt"]
    assert "无首帧" in r["ref_note"]


def test_missing_refs_multi_ref_settles_to_t2v():
    shot = _norm_shot({"id": "s1", "duty_en": "she turns slowly",
                       "duration_s": 5, "gen_mode": "multi-ref"}, 0)
    r = build_pixai(shot, CHAR, "sfw", "startframe", "tsubaki-video")
    assert r["gen_mode_eff"] == "t2v"
    assert "@image1" not in r["prompt"]


def test_preformatted_ref_names_reference_not_first_frame():
    """预写正文+参考图（无首帧）：锚句按参考口径写，不谎称首帧。"""
    shot = _norm_shot({"id": "s1", "duty_en": "[0-5s] she turns slowly",
                       "duration_s": 5, "gen_mode": "multi-ref",
                       "images": [{"name": "r.png", "kind": "ref",
                                   "role": "character"}]}, 0)
    r = build_pixai(shot, CHAR, "sfw", "startframe", "tsubaki-video")
    assert r["preformatted"] is True
    assert "character reference throughout" in r["prompt"]
    assert "first frame" not in r["prompt"]


def test_preformatted_first_frame_keeps_first_frame_anchor():
    shot = _norm_shot({"id": "s1", "duty_en": "[0-5s] she turns slowly",
                       "duration_s": 5, "gen_mode": "i2v-first",
                       "images": [{"name": "f.png", "kind": "first"}]}, 0)
    r = build_pixai(shot, CHAR, "sfw", "startframe", "tsubaki-video")
    assert "from the attached first frame" in r["prompt"]
