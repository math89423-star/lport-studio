"""blueprint_to_novelai 插件级测试（假 LLM，零网络零扣费）

验证 execute() 的接线：
- LLM 吐出 <<<PROMPT>>> + <<<CHAR>>> 块 → prompt 拼成完整扁平串
- base_prompt = 画面层；character_prompts = 角色层（顺序 = 画面顺序）
- 老格式（无 CHAR 块）→ prompt 原样，character_prompts 空（零回归）
"""

import json
import sys
from pathlib import Path

import pytest

_REPO = Path(__file__).resolve().parents[4]
if str(_REPO) not in sys.path:
    sys.path.insert(0, str(_REPO))
_PLUGINS = _REPO / "app" / "plugins"
if str(_PLUGINS) not in sys.path:
    sys.path.insert(0, str(_PLUGINS))
_BACKEND = _REPO / "app" / "backend"
if str(_BACKEND) not in sys.path:
    sys.path.insert(0, str(_BACKEND))

from app.plugins.functional.visual_blueprint_system.blueprint_to_novelai.plugin import (  # noqa: E402
    BlueprintToNovelAIPlugin,
)

BASE = ("masterpiece, best quality, very aesthetic, absurdres, 2girls, side-by-side, "
        "old bookshop, wooden shelves, warm lamplight, dusk outside, anime style")
CHAR1 = "girl, silver short hair, white shirt, dark apron, closed-lip smile, looking down"
CHAR2 = "girl, black long hair, navy trench coat, averted gaze, slightly parted lips"

RAW_NEW = (
    "<<<PROMPT>>>\n" + BASE + "\n<<<END>>>\n"
    "<<<CHAR>>>\n" + CHAR1 + "\n<<<ENDCHAR>>>\n"
    "<<<CHAR>>>\n" + CHAR2 + "\n<<<ENDCHAR>>>\n"
)
RAW_LEGACY = "<<<PROMPT>>>\n" + BASE + ", " + CHAR1 + ", " + CHAR2 + "\n<<<END>>>\n"

IR = {
    "meta": {"source_type": "text", "task_mode": "general", "language": "zh"},
    "dimension_narratives": {
        "character": {"cn": "银发店员与黑发客人", "en": "clerk and visitor"},
        "scene": {"cn": "旧书店", "en": "old bookshop"},
    },
    "key_concepts": [],
}


class _FakeLLM:
    """只回固定文本的假 LLM 客户端（零网络零扣费）。"""

    def __init__(self, raw):
        self.raw = raw
        self.calls = []

    def get_llm_config_from_db(self, llm_config_id):
        return {"id": llm_config_id or "fake", "provider": "fake", "model_name": "fake"}

    async def call_api(self, llm_config=None, system_prompt=None, user_prompt=None,
                       requested_max_tokens=None, json_mode=False):
        self.calls.append({"system": system_prompt, "user": user_prompt})
        return self.raw, "text", None


def _run(raw, monkeypatch):
    plugin = BlueprintToNovelAIPlugin()
    plugin.llm_client = _FakeLLM(raw)
    monkeypatch.setattr(
        plugin, "skill_loader",
        type("SL", (), {"load_skill": staticmethod(lambda *a, **k: "skill body")})(),
    )
    import asyncio
    return asyncio.run(plugin.execute({
        "visual_blueprint": IR, "llm_config_id": "", "task_type": "txt2img",
    }, {}))


def test_new_format_splits_base_and_characters(monkeypatch):
    out = _run(RAW_NEW, monkeypatch)
    assert out["base_prompt"] == BASE
    assert out["character_prompts"] == [{"prompt": CHAR1}, {"prompt": CHAR2}]


def test_new_format_prompt_is_complete_flat(monkeypatch):
    """扁平 prompt 必须是「质量栈 → 人数 → 角色 → 场景」的完整一条。"""
    out = _run(RAW_NEW, monkeypatch)
    flat = out["prompt"]
    assert "2girls" in flat
    assert CHAR1 in flat and CHAR2 in flat
    assert flat.index("2girls") < flat.index(CHAR1) < flat.index(CHAR2) < flat.index("old bookshop")
    # 画面层与角色层不许重叠
    assert flat.count("silver short hair") == 1


def test_legacy_format_unchanged(monkeypatch):
    """老格式（无 CHAR 块）→ prompt 原样、character_prompts 空（零回归）。"""
    out = _run(RAW_LEGACY, monkeypatch)
    assert out["prompt"] == BASE + ", " + CHAR1 + ", " + CHAR2
    assert out["character_prompts"] == []
    assert out["base_prompt"] == out["prompt"]


def test_discipline_prompt_mentions_character_blocks(monkeypatch):
    """system prompt 里必须钉住分角色交付规则（否则模型不会分块）。"""
    plugin = BlueprintToNovelAIPlugin()
    plugin.llm_client = _FakeLLM(RAW_NEW)
    monkeypatch.setattr(
        plugin, "skill_loader",
        type("SL", (), {"load_skill": staticmethod(lambda *a, **k: "skill body")})(),
    )
    import asyncio
    asyncio.run(plugin.execute({
        "visual_blueprint": IR, "llm_config_id": "", "task_type": "txt2img",
    }, {}))
    system_text = plugin.llm_client.calls[0]["system"]
    assert "<<<CHAR>>>" in system_text
    assert "char_captions" in system_text or "分角色" in system_text
    # 纪律块必须排在 skill 内容之后（= 最高优先级，覆盖 skill 里的旧输出形状）
    assert system_text.index("<<<CHAR>>>") > system_text.index("输出纪律")
