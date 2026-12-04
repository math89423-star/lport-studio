"""seg_prompt 确定性逻辑测试（纯函数，无需 LLM）。"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent.parent.parent))

from functional.seg_prompt.plugin import (
    build_skeleton, lint_segs, total_seconds, merge_llm, SegPromptPlugin,
)


def test_skeleton_one_shot_one_seg():
    segs = build_skeleton([{"shot_id": "sh_001", "duty_cn": "进场",
                            "duration_s": 5, "crop": "medium",
                            "sound_cn": "阿梨：今晚别走。",
                            "key_text_en": "a girl enters"}])
    assert len(segs) == 1
    assert segs[0]["seg_id"] == "SEG-01"
    assert segs[0]["shot_id"] == "sh_001"
    assert segs[0]["duration_s"] == 5
    # 台词照抄
    assert segs[0]["dialogue_cn"] == "阿梨：今晚别走。"
    # 参考一律待补
    assert segs[0]["ref_status"] == "待补"
    assert "起始帧画面" in segs[0]["ref_missing"]


def test_lint_ok():
    assert lint_segs(build_skeleton([{"shot_id": "s1", "duration_s": 5}])) == []


def test_lint_missing_duration_is_pending_not_missing():
    w = lint_segs(build_skeleton([{"shot_id": "s1"}]))
    assert any("挂起" in x for x in w)


def test_total_seconds_skips_unresolved():
    segs = build_skeleton([{"shot_id": "s1", "duration_s": 5},
                           {"shot_id": "s2"},
                           {"shot_id": "s3", "duration_s": -2}])
    assert total_seconds(segs) == 5.0


def test_merge_llm_by_seg_id():
    segs = build_skeleton([{"shot_id": "s1", "duration_s": 5},
                           {"shot_id": "s2", "duration_s": 6}])
    n = merge_llm(segs, [{"seg_id": "SEG-02", "director_cn": "导演句",
                          "camera_note": "固定机位：观察"},
                         {"seg_id": "SEG-99", "director_cn": "幽灵"}])
    assert n == 1
    assert segs[1]["director_cn"] == "导演句"
    assert segs[1]["camera_note"] == "固定机位：观察"
    assert segs[0]["director_cn"] == ""


def test_metadata_sentence():
    m = SegPromptPlugin().metadata
    assert m.name == "seg_prompt"
    assert "分镜" in m.tags
    assert "【" not in m.description and "前置" not in m.description
