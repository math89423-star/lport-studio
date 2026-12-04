"""blueprint_to_tsubaki 插件级测试（假 LLM，零网络零扣费）

验证：
- 输入/输出 schema 契约
- task_mode 含 comic
- comic_page 透传：用户提示词里出现整页规格（Panel/水位/台词）
- 非漫画模式：用户提示词是五槽自然语言口径
- execute() 走 LLM 骨架（假 LLM 吐 <<<PROMPT>>>）
"""

import asyncio
import sys
from pathlib import Path

import pytest

_REPO = Path(__file__).resolve().parents[4]
for _p in (_REPO, _REPO / "app" / "plugins", _REPO / "app" / "backend"):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

from app.plugins.functional.visual_blueprint_system.blueprint_to_tsubaki.plugin import (  # noqa: E402
    BlueprintToTsubakiInput,
    BlueprintToTsubakiOutput,
    BlueprintToTsubakiPlugin,
)

IR = {
    "meta": {"source_type": "intent", "task_mode": "general", "language": "zh"},
    "dimension_narratives": {
        "director_notes": {"cn": "黄昏的旧书店，两个女孩隔着书架对望", "en": ""},
        "character": {"cn": "银发短发的店员；黑长发的客人", "en": ""},
        "clothing": {"cn": "白衬衫深色围裙；藏青风衣", "en": ""},
        "scene": {"cn": "旧书店内部，木质书架，暖黄灯光", "en": ""},
        "lighting": {"cn": "暖黄灯光从侧面打来", "en": ""},
    },
    "key_concepts": [],
}

COMIC_PAGE = {
    "title": "旧书店的黄昏",
    "style_base": "细线稿，网点过渡",
    "characters": [{"id": "A", "desc": "银发店员", "anchor": "short silver hair"}],
    "pages": [{
        "page": 1, "layout": "stack_4",
        "panels": [
            {"index": 1, "shot": "中景", "camera": "平视", "tier": "safe",
             "clothing_level": "L1", "action": "店员把书递给客人",
             "dialogue": "「……鍵、閉めた?」", "light": "吊灯自上方"},
            {"index": 2, "shot": "近景", "camera": "平视", "tier": "sensitive",
             "clothing_level": "L1", "action": "客人别开视线"},
        ],
    }],
}


def test_plugin_metadata():
    p = BlueprintToTsubakiPlugin()
    m = p.metadata
    assert m.name == "blueprint_to_tsubaki"
    assert "Tsubaki" in m.display_name


def test_input_schema_has_comic_task_mode():
    opts = BlueprintToTsubakiInput.model_fields["task_mode_override"].json_schema_extra["options"]
    values = [o["value"] for o in opts]
    assert "comic" in values
    assert "general" in values


def test_input_schema_declares_comic_page():
    assert "comic_page" in BlueprintToTsubakiInput.model_fields
    assert "panel_plan" not in BlueprintToTsubakiOutput.model_fields


def test_build_user_prompt_normal_mode():
    p = BlueprintToTsubakiPlugin()
    up = p._build_user_prompt(IR, "zh", effective_task_mode="general")
    assert "维度叙事" in up
    assert "主体 → 细节 → 构图机位 → 光 → 风格" in up
    assert "不写 tag 堆" in up
    assert "漫画页规格" not in up


def test_build_user_prompt_comic_mode():
    p = BlueprintToTsubakiPlugin()
    ir = dict(IR)
    ir["comic_page"] = COMIC_PAGE
    up = p._build_user_prompt(ir, "zh", effective_task_mode="comic")
    assert "漫画页规格" in up
    assert "第 1 格" in up
    assert "safe" in up
    assert "台词" in up
    assert "Panel 1..N" in up


def test_comic_mode_demands_exact_panel_count():
    p = BlueprintToTsubakiPlugin()
    ir = dict(IR)
    ir["comic_page"] = COMIC_PAGE
    up = p._build_user_prompt(ir, "zh", effective_task_mode="comic")
    assert "必须输出 2 段" in up
    assert "不许合并" in up


def test_max_prompt_chars_relaxes_for_page():
    p = BlueprintToTsubakiPlugin()
    ir = dict(IR)
    ir["comic_page"] = COMIC_PAGE
    assert p._max_prompt_chars(ir, "comic") > 2000
    assert p._max_prompt_chars(IR, "general") == 2000

def test_requested_max_tokens_grows_for_page():
    p = BlueprintToTsubakiPlugin()
    ir = dict(IR)
    ir["comic_page"] = COMIC_PAGE
    assert p._requested_max_tokens(ir, "comic") > 1400
    assert p._requested_max_tokens(IR, "general") == 1400


def test_long_page_prompt_is_acceptable_with_relaxed_cap():
    from app.plugins.functional.visual_blueprint_system.common.family_translator_base import (
        prompt_acceptable,
    )
    long_page = "Panel 1: " + ("x" * 1500) + "\nPanel 2: " + ("y" * 1500)
    assert not prompt_acceptable(long_page)          # 基线上限 2000 → 判不合格
    assert prompt_acceptable(long_page, 6000)        # 整页模式放宽 → 合格


class _FakeLLM:
    def __init__(self, raw):
        self._raw = raw

    def get_llm_config_from_db(self, _id):
        return {"provider": "opencode", "model": "fake", "api_key": "x"}

    def get_llm_config_options(self):
        return []

    def get_default_llm_config_id(self):
        return "1"

    async def call_api(self, **_kw):
        return self._raw, None, None


def test_execute_returns_prompt():
    p = BlueprintToTsubakiPlugin()
    p.llm_client = _FakeLLM(
        "<<<PROMPT>>>\nA black-haired woman in her late twenties stands in an old bookshop at dusk, "
        "warm lamplight from a single desk lamp tracing the edge of her shoulder, "
        "medium shot from slightly below, anime illustration with crisp clean linework.\n<<<END>>>"
    )
    out = asyncio.run(p.execute({"visual_blueprint": IR}, {}))
    assert out["prompt"].startswith("A black-haired woman")
    assert out["safety_report"]["status"] in ("pass", "warn", "fail")


def test_execute_injects_comic_page_into_ir():
    p = BlueprintToTsubakiPlugin()
    seen = {}

    async def call_api(**kw):
        seen["user_prompt"] = kw.get("user_prompt", "")
        return "<<<PROMPT>>>\nA manga page.\n<<<END>>>", None, None

    fake = _FakeLLM("")
    fake.call_api = call_api
    p.llm_client = fake
    asyncio.run(p.execute({"visual_blueprint": IR, "comic_page": COMIC_PAGE}, {}))
    assert "漫画页规格" in seen["user_prompt"]
    assert "stack_4" in seen["user_prompt"]
