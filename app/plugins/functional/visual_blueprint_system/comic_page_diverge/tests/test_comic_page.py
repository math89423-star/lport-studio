"""comic_page_diverge 单元测试（假 LLM，零网络零扣费）

覆盖：
- JSON 解析（围栏 / 前言 / 非法）
- 计划归一（格型/档位/L 档/排版模板/连续性补齐）
- 每格叙事与整页叙事拼装
- execute() 接线（成功路径 / 解析失败路径）
"""

import asyncio
import json
import asyncio
import sys
from pathlib import Path

import pytest

_REPO = Path(__file__).resolve().parents[4]
for _p in (_REPO, _REPO / "app" / "plugins", _REPO / "app" / "backend"):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

from app.plugins.functional.visual_blueprint_system.comic_page_diverge.plugin import (  # noqa: E402
    ComicPageDivergePlugin,
    build_page_narrative,
    build_panel_narratives,
    extract_json_object,
    normalize_plan,
)

PLAN = {
    "title": "旧书店的黄昏",
    "style_base": "细线稿，网点过渡，暖色限定",
    "characters": [
        {"id": "A", "desc": "银发店员", "anchor": "short silver hair"},
        {"id": "B", "desc": "黑发客人", "anchor": "long black hair"},
    ],
    "pages": [
        {
            "page": 1,
            "layout": "stack_4",
            "panels": [
                {"index": 1, "panel_type": "establishing", "grid": "wide", "shot": "中景",
                 "camera": "平视", "action": "店员把书递给客人", "dialogue": "「……鍵、閉めた?」",
                 "sfx": "", "tier": "safe", "clothing_level": "L0", "props": "门把手",
                 "continuity": "", "light": "门厅吊灯自上方打来"},
                {"index": 2, "panel_type": "emotional", "grid": "medium", "shot": "近景",
                 "camera": "平视", "action": "客人别开视线", "tier": "safe",
                 "clothing_level": "L0", "props": "门把手", "light": "同前"},
                {"index": 3, "panel_type": "action", "grid": "medium", "shot": "中景",
                 "camera": "侧 3/4", "action": "两人坐在窗边翻书", "tier": "sensitive",
                 "props": "书页", "light": "床头灯自右侧"},
                {"index": 4, "panel_type": "closeup", "grid": "strip", "shot": "特写",
                 "camera": "俯视", "action": "手指按住书页", "tier": "sensitive",
                 "props": "书页", "light": "床头灯自右侧"},
            ],
        }
    ],
}


# ── JSON 解析 ──────────────────────────────────────────────────
def test_extract_plain_json():
    assert extract_json_object('{"a": 1}') == {"a": 1}


def test_extract_fenced_json():
    raw = '```json\n{"a": 1}\n```'
    assert extract_json_object(raw) == {"a": 1}


def test_extract_with_preamble():
    raw = '好的，以下是计划：\n{"pages": []}\n希望有帮助。'
    assert extract_json_object(raw) == {"pages": []}


def test_extract_garbage_returns_none():
    assert extract_json_object("完全不是 JSON") is None
    assert extract_json_object("") is None
    assert extract_json_object('{"broken": ') is None


def test_extract_ignores_braces_inside_strings():
    raw = '{"dialogue": "他说 {这里}", "n": 2}'
    assert extract_json_object(raw)["n"] == 2


# ── 归一 ────────────────────────────────────────────────────────
def test_normalize_fills_defaults_and_continuity():
    plan = normalize_plan(PLAN, page_count=1, tier="safe")
    panels = plan["pages"][0]["panels"]
    assert len(panels) == 4
    # 第 2 格没写 continuity → 按上一格补
    assert "第 1 格" in panels[1]["continuity"]
    assert panels[1]["clothing_level"] == "L0"
    # 指定档位下的非法 tier → 继承入参
    assert panels[2]["tier"] == "sensitive"


def test_normalize_clamps_tier_and_layout():
    bad = {"pages": [{"layout": "nope", "panels": [{"tier": "wild", "clothing_level": "L9"}]}]}
    plan = normalize_plan(bad, page_count=1, tier="sensitive")
    p = plan["pages"][0]["panels"][0]
    assert plan["pages"][0]["layout"] in ("stack_4", "grid_2x2")
    assert p["tier"] == "sensitive"
    assert p["clothing_level"] == "L1"   # sensitive 默认 L1


def test_normalize_page_count_limits():
    plan = normalize_plan(PLAN, page_count=1, tier="safe")
    assert len(plan["pages"]) == 1


def test_normalize_keeps_characters():
    plan = normalize_plan(PLAN, page_count=1, tier="safe")
    assert plan["characters"][0]["anchor"] == "short silver hair"


# ── 叙事拼装 ────────────────────────────────────────────────────
def test_build_panel_narratives_shape():
    plan = normalize_plan(PLAN, page_count=1, tier="safe")
    ns = build_panel_narratives(plan)
    assert len(ns) == 4
    assert ns[0]["page"] == 1 and ns[0]["panel"] == 1
    assert ns[0]["narrative_text"].endswith("。")
    # 台词不进画面叙事
    assert "鍵" not in ns[0]["narrative_text"]


def test_build_page_narrative_mentions_page():
    plan = normalize_plan(PLAN, page_count=1, tier="safe")
    ns = build_panel_narratives(plan)
    text = build_page_narrative(plan, ns)
    assert "第 1 页" in text
    assert "旧书店的黄昏" in text


# ── execute 接线 ────────────────────────────────────────────────
class _FakeLLM:
    def __init__(self, raw):
        self._raw = raw
        self.calls = 0

    def get_llm_config_from_db(self, _id):
        return {"provider": "opencode", "model": "fake", "api_key": "x"}

    def get_llm_config_options(self):
        return []

    def get_default_llm_config_id(self):
        return "1"

    def get_vlm_config_options(self):
        return []

    async def call_api(self, **_kw):
        self.calls += 1
        return self._raw, None, None


def test_execute_success(monkeypatch):
    plugin = ComicPageDivergePlugin()
    plugin.llm_client = _FakeLLM(json.dumps(PLAN, ensure_ascii=False))
    out = asyncio.run(plugin.execute({"premise": "旧书店的黄昏", "tier": "safe"}, {}))
    assert out["panel_plan"]["title"] == "旧书店的黄昏"
    assert len(out["panel_narratives"]) == 4
    assert out["comic_report"]["stage"] == "done"
    assert out["comic_report"]["panels"] == 4


def test_execute_retries_then_succeeds(monkeypatch):
    plugin = ComicPageDivergePlugin()
    fake = _FakeLLM("不是 JSON")
    calls = {"n": 0}

    async def call_api(**_kw):
        calls["n"] += 1
        if calls["n"] == 1:
            return "完全不是 JSON", None, None
        return json.dumps(PLAN, ensure_ascii=False), None, None

    fake.call_api = call_api
    plugin.llm_client = fake
    out = asyncio.run(plugin.execute({"premise": "x"}, {}))
    assert calls["n"] == 2
    assert out["comic_report"]["stage"] == "done"


def test_execute_parse_failure_returns_error():
    plugin = ComicPageDivergePlugin()
    plugin.llm_client = _FakeLLM("完全不是 JSON")
    out = asyncio.run(plugin.execute({"premise": "x"}, {}))
    assert out["panel_plan"] == {}
    assert out["panel_narratives"] == []
    assert out["comic_report"]["stage"] == "fail"
    assert out["comic_report"]["errors"]


def test_execute_requires_input():
    plugin = ComicPageDivergePlugin()
    plugin.llm_client = _FakeLLM("{}")
    out = asyncio.run(plugin.execute({}, {}))
    assert out["comic_report"]["stage"] == "fail"


# ── 编排层扇出 ───────────────────────────────────────────────────────
def test_expand_page_to_panel_tasks():
    from app.plugins.functional.visual_blueprint_system.comic_page_diverge.plugin import (
        expand_page_to_panel_tasks,
    )
    plan = normalize_plan(PLAN, page_count=1, tier="safe")
    tasks = expand_page_to_panel_tasks(plan, page_index=1)
    assert len(tasks) == 4
    t = tasks[0]
    assert t["narrative_text"]
    assert t["ir_meta"]["task_mode"] == "comic"
    assert t["ir_meta"]["comic_tier"] in ("safe", "sensitive")
    assert t["ir_meta"]["comic_style_base"]
    assert t["engine_hint"]["size"]
    # 有台词的格 → 气泡规格；没台词的格 → 空（不硬造）
    assert tasks[0]["bubble"]["text"].startswith("「")
    assert tasks[0]["bubble"]["shape"] == "round"
    assert tasks[1]["bubble"] == {}


def test_expand_page_tasks_wrong_page_returns_empty():
    from app.plugins.functional.visual_blueprint_system.comic_page_diverge.plugin import (
        expand_page_to_panel_tasks,
    )
    plan = normalize_plan(PLAN, page_count=1, tier="safe")
    assert expand_page_to_panel_tasks(plan, page_index=9) == []


def test_panel_narrative_carries_tier_and_style():
    """逐格叙事必须带档位/衣物/画风三句（否则下游提示词会掉档）。"""
    plan = normalize_plan(PLAN, page_count=1, tier="safe")
    ns = build_panel_narratives(plan)
    text = ns[2]["narrative_text"]
    assert "档位" in text
    assert "衣物状态" in text
    assert "画风基底" in text
