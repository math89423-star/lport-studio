"""Suli 收件箱自动回执（视频快通道）测试 — 后端。

覆盖（全部可注入、不碰真实网络/插件仓）：
- 只认 `PKG-EP-*` 且有 `package.json` 的目录
- 回传体形状（`shot_id/prompt/source`）与回执行必填
  （Suli `receipts.REQUIRED` 五键）+ `task_id` 确定性
- 重试幂等：已登记的镜不再 POST 回执
- 真插件 e2e：中文 SFX/中文身份进自动机后正文零 CJK 泄漏
"""

import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src.services import suli_autowatch as watch  # noqa: E402


def _pkg(tmp: Path, name: str, shots, character=None, project="P1", episode="EP-5BE686"):
    d = tmp / name
    d.mkdir(parents=True, exist_ok=True)
    pkg = {"package_id": name, "episode_id": episode, "project_id": project,
           "engine": "pixai", "video_model": "tsubaki-video",
           "ref_mode_default": "startframe", "shots": shots}
    (d / "package.json").write_text(json.dumps(pkg, ensure_ascii=False), encoding="utf-8")
    if character is not None:
        (d / "character.json").write_text(json.dumps(character, ensure_ascii=False),
                                          encoding="utf-8")
    return d


SHOT = {"id": "SHOT-01", "duty_en": "she turns slowly", "duration_s": 5,
        "gen_mode": "i2v-first",
        "images": [{"name": "f.png", "kind": "first"}]}
CHAR = {"name": "Firefly", "dims": {"identity": "a young adult woman",
        "hairstyle": "long silver hair", "face": "amber eyes",
        "physique": "", "anchor_en": ""}, "outfits_text": "white dress"}


def _fake_run(items):
    def _run(inputs):
        assert inputs["shots_json"], "空镜不应进执行器"
        return {"video_prompts_json": items}
    return _run


def test_scan_only_picks_story_packages_with_manifest(tmp_path):
    _pkg(tmp_path, "PKG-EP-5BE686-1", [SHOT])
    (tmp_path / "PKG-ART-xxx").mkdir()
    (tmp_path / "PKG-EP-NOMANIFEST-1").mkdir()
    (tmp_path / "random").mkdir()
    got = [d.name for d in watch.inbox_package_dirs(str(tmp_path))]
    assert got == ["PKG-EP-5BE686-1"]


def test_process_posts_push_body_and_receipts(tmp_path):
    d = _pkg(tmp_path, "PKG-EP-5BE686-1", [SHOT], CHAR)
    items = [{"shot_id": "SHOT-01", "engine": "pixai", "video_model": "tsubaki-video",
              "ref_mode": "startframe", "gen_mode": "i2v-first", "gen_mode_eff": "i2v-first",
              "duration_s": 5, "prompt": "Beat. SFX: quiet room tone.",
              "refs": [{"tag": "@image1", "name": "f.png", "kind": "first", "role": ""}],
              "ref_note": "", "applied": [], "tier": "sfw"}]
    calls = []

    def poster(url, body):
        calls.append((url, body))
        if url.endswith("/video-prompts/import"):
            return {"updated": ["SHOT-01"], "missing": []}
        if url.endswith("/api/v1/receipts"):
            return {"ok": True}
        raise AssertionError(url)

    res = watch.process_package(
        d, run_video=_fake_run(items), poster=poster,
        getter=lambda url: {"data": []}, suli_base="http://suli:5001")
    assert res["ok"] and res["updated"] == ["SHOT-01"] and res["receipts_posted"] == 1

    push_url, push_body = calls[0]
    assert push_url.endswith("/shots/video-prompts/import")
    assert push_body["episode_id"] == "EP-5BE686"
    assert push_body["source"] == watch.SOURCE
    assert push_body["prompts"][0]["shot_id"] == "SHOT-01"

    rec_url, row = calls[1]
    assert rec_url.endswith("/api/v1/receipts")
    for k in ("package_id", "shot_id", "task_id", "engine", "status"):
        assert row[k], k
    assert row["task_id"] == "PKG-EP-5BE686-1/SHOT-01/video"
    assert row["episode_id"] == "EP-5BE686"


def test_receipts_are_deduplicated_on_retry(tmp_path):
    d = _pkg(tmp_path, "PKG-EP-5BE686-1", [SHOT], CHAR)
    items = [{"shot_id": "SHOT-01", "engine": "pixai", "prompt": "x",
              "refs": [], "ref_note": "", "applied": []}]
    posted = []

    def poster(url, body):
        posted.append(url)
        if url.endswith("/video-prompts/import"):
            return {"updated": ["SHOT-01"], "missing": []}
        return {"ok": True}

    def getter(url):
        return {"data": [{"task_id": "PKG-EP-5BE686-1/SHOT-01/video"}]}

    res = watch.process_package(
        d, run_video=_fake_run(items), poster=poster,
        getter=getter, suli_base="http://suli:5001")
    assert res["receipts_posted"] == 0 and res["skipped_receipts"] == 1
    assert [u for u in posted if u.endswith("/api/v1/receipts")] == []


def test_durable_receipt_rejection_does_not_retry(tmp_path):
    d = _pkg(tmp_path, "PKG-EP-OLD-1", [SHOT], CHAR)
    items = [{"shot_id": "SHOT-01", "engine": "pixai", "prompt": "x",
              "refs": [], "ref_note": "", "applied": []}]

    def poster(url, body):
        if url.endswith("/video-prompts/import"):
            return {"updated": ["SHOT-01"], "missing": []}
        raise RuntimeError("Suli http://x/api/v1/receipts HTTP 409: CONFLICT")

    res = watch.process_package(
        d, run_video=_fake_run(items), poster=poster,
        getter=lambda url: {"data": []}, suli_base="http://suli:5001")
    assert res["ok"] and res["receipts_posted"] == 0
    assert len(res["receipts_rejected"]) == 1


def test_transient_receipt_error_raises_for_retry(tmp_path):
    d = _pkg(tmp_path, "PKG-EP-OLD-1", [SHOT], CHAR)
    items = [{"shot_id": "SHOT-01", "engine": "pixai", "prompt": "x",
              "refs": [], "ref_note": "", "applied": []}]

    def poster(url, body):
        if url.endswith("/video-prompts/import"):
            return {"updated": ["SHOT-01"], "missing": []}
        raise ConnectionError("reset by peer")

    with pytest.raises(ConnectionError):
        watch.process_package(
            d, run_video=_fake_run(items), poster=poster,
            getter=lambda url: {"data": []}, suli_base="http://suli:5001")


def test_scan_once_marks_done_and_skips_next_round(tmp_path):
    _pkg(tmp_path, "PKG-EP-5BE686-1", [SHOT], CHAR)
    state = str(tmp_path / "state.json")
    items = [{"shot_id": "SHOT-01", "engine": "pixai", "prompt": "x",
              "refs": [], "ref_note": "", "applied": []}]
    poster = lambda url, body: ({"updated": ["SHOT-01"], "missing": []}
                                if "video-prompts" in url else {"ok": True})
    s1 = watch.scan_once(str(tmp_path), state, run_video=_fake_run(items),
                         poster=poster, getter=lambda url: {"data": []},
                         suli_base="http://suli:5001")
    assert s1["done"] == ["PKG-EP-5BE686-1"]
    s2 = watch.scan_once(str(tmp_path), state, run_video=_fake_run(items),
                         poster=poster, getter=lambda url: {"data": []},
                         suli_base="http://suli:5001")
    assert s2["checked"] == 0 and s2["done"] == []


def test_e2e_real_video_plugin_drops_chinese(tmp_path):
    """真插件走自动机编排：中文身份/SFX 不得进回传正文。"""
    plugins = Path(__file__).resolve().parents[2] / "plugins"
    if str(plugins) not in sys.path:
        sys.path.insert(0, str(plugins))
    from functional.video_prompt.plugin import build_pixai, _norm_shot

    zh_shot = {"id": "SHOT-01", "duty_en": "she turns slowly", "duration_s": 5,
               "sound": "夜风轻拂", "gen_mode": "i2v-first",
               "images": [{"name": "f.png", "kind": "first"}]}
    zh_char = {"identity": "崩坏流萤", "hairstyle": "银白长发",
               "face": "琥珀色眼瞳", "anchor_en": "", "outfits_text": ""}
    d = _pkg(tmp_path, "PKG-EP-5BE686-1", [zh_shot], None)

    def real_run(inputs):
        rows = []
        for i, s in enumerate(inputs["shots_json"]):
            rows.append(build_pixai(_norm_shot(s, i), zh_char, "", "startframe",
                                    "tsubaki-video"))
        return {"video_prompts_json": rows}

    bodies = []

    def poster(url, body):
        bodies.append((url, body))
        if url.endswith("/video-prompts/import"):
            return {"updated": ["SHOT-01"], "missing": []}
        return {"ok": True}

    res = watch.process_package(
        d, run_video=real_run, poster=poster,
        getter=lambda url: {"data": []}, suli_base="http://suli:5001")
    assert res["ok"]
    prompt = bodies[0][1]["prompts"][0]["prompt"]
    assert "夜风" not in prompt and "崩坏" not in prompt


def test_missing_frames_are_not_backfilled(tmp_path):
    """缺失就是缺失：无图之镜不塞立绘兜底，回传正文无 @image，ref_mode 为 t2v。"""
    plugins = Path(__file__).resolve().parents[2] / "plugins"
    if str(plugins) not in sys.path:
        sys.path.insert(0, str(plugins))
    from functional.video_prompt.plugin import build_pixai, _norm_shot

    bare = {"id": "SHOT-01", "duty_en": "she turns slowly", "duration_s": 5,
            "gen_mode": "i2v-first"}
    d = _pkg(tmp_path, "PKG-EP-5BE686-1", [bare], CHAR)
    seen = {}

    def real_run(inputs):
        seen["shots"] = inputs["shots_json"]
        assert "fallback_refs" not in inputs["shots_json"][0]
        rows = [build_pixai(_norm_shot(inputs["shots_json"][0], 0), CHAR, "",
                             "startframe", "tsubaki-video")]
        return {"video_prompts_json": rows}

    bodies = []

    def poster(url, body):
        bodies.append((url, body))
        if url.endswith("/video-prompts/import"):
            return {"updated": ["SHOT-01"], "missing": []}
        return {"ok": True}

    res = watch.process_package(
        d, run_video=real_run, poster=poster,
        getter=lambda url: {"data": []}, suli_base="http://suli:5001")
    assert res["ok"]
    item = bodies[0][1]["prompts"][0]
    assert "@image1" not in item["prompt"]
    assert item["gen_mode_eff"] == "t2v" and item["ref_mode"] == "t2v"
    assert "refs" not in item  # 无图就不挂图
