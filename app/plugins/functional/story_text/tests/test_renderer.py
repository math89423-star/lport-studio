"""story_text 确定性门禁测试（纯函数，无需 LLM）。"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent.parent.parent))

from functional.story_text.plugin import (
    lint_shots, lint_dialogue, _extract_json, to_suli_shots, from_suli_shots,
)
from functional.story_text.schemas import StoryTextInput


def test_lint_shots_ok():
    assert lint_shots([{"shot_id": "sh_001", "duty_cn": "进场",
                        "duration_s": 5, "crop": "medium"}]) == []


def test_lint_shots_missing():
    w = lint_shots([{"shot_id": "sh_001"}])
    assert any("duty_cn" in x for x in w)


def test_lint_dialogue_ok():
    assert lint_dialogue("阿梨：今晚别走。") == []


def test_lint_dialogue_empty():
    assert lint_dialogue("") == ["script 为空"]


def test_extract_json_array():
    j = _extract_json('...```json\n[{"a": 1}]\n```...')
    assert j == [{"a": 1}]


def test_v02_images_default_empty():
    m = StoryTextInput(premise_text=" test ")
    assert m.edit_image is None
    assert m.ref_images == []
    assert m.vlm_config_id == ""


def test_v02_edit_image_normalize():
    assert StoryTextInput(edit_image="").edit_image is None
    assert StoryTextInput(edit_image="/api/generate/image/x/1.png").edit_image == "/api/generate/image/x/1.png"
    m = StoryTextInput(edit_image={"path": "/p/1.png", "url": "/u/1.png"})
    assert m.edit_image == "/p/1.png"


def test_v02_ref_images_normalize():
    m = StoryTextInput(ref_images=["/u/1.png", "", {"url": "/u/2.png"}, {"name": "x"}])
    assert m.ref_images == ["/u/1.png", "/u/2.png"]
    m2 = StoryTextInput(ref_images="/u/only.png")
    assert m2.ref_images == ["/u/only.png"]
    many = [f"/u/{i}.png" for i in range(10)]
    assert len(StoryTextInput(ref_images=many).ref_images) == 6


def test_v02_frontend_payload_validates():
    """前端 buildPayload 形状（edit_image/ref_images 进真字段）须过 schema。"""
    m = StoryTextInput(premise_text="守塔少女", mode="diverge",
                       edit_image=None, ref_images=["/u/1.png"])
    assert m.mode == "diverge"
    assert m.ref_images == ["/u/1.png"]


def test_lint_shots_accepts_suli_alias():
    s = [{"shot_id": "SHOT-001", "purpose": "进场",
          "duration_seconds": 5, "framing": {"size": "medium"}}]
    assert lint_shots(s) == []


def test_suli_roundtrip_minimal_subset():
    lport = [{"shot_id": "sh_001", "duty_cn": "进场",
              "duration_s": 5, "crop": "medium",
              "sound_cn": "风声", "key_text_en": "girl enters"}]
    suli = to_suli_shots(lport)
    assert suli[0]["duration_seconds"] == 5
    assert suli[0]["framing"]["size"] == "medium"
    assert suli[0]["purpose"] == "进场"
    back = from_suli_shots(suli)
    assert back[0]["duty_cn"] == "进场"
    assert back[0]["duration_s"] == 5
    assert back[0]["crop"] == "medium"
    assert lint_shots(back) == []
