"""角色块数一致性校验测试（人数 tag ↔ 角色块数）

真实翻车：base 里写着 2girls，模型却吐了 0 个 <<<CHAR>>> 块 →
画面里两个人都没了（实测第 4 格只出光影）。这里钉住：
- 人数 tag 与角色块数不一致 → 判不合格 → 重试
- 重试后仍不一致 → **降级交付**（不失败节点），并保留告警路径
- 人数 tag 认不出 → 放行（不做无根据的拒绝）
"""

import asyncio
import sys
from pathlib import Path

import pytest

_REPO = Path(__file__).resolve().parents[4]
for _p in (_REPO, _REPO / "app" / "plugins", _REPO / "app" / "backend"):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

from app.plugins.functional.visual_blueprint_system.blueprint_to_novelai.plugin import (  # noqa: E402
    BlueprintToNovelAIPlugin,
)
from app.plugins.functional.visual_blueprint_system.common.char_prompts import (  # noqa: E402
    char_blocks_match_count,
    count_tag_characters,
)

IR = {
    "meta": {"source_type": "text", "task_mode": "comic", "language": "zh"},
    "dimension_narratives": {
        "character": {"cn": "银发店员与黑发客人", "en": "clerk and visitor"},
        "scene": {"cn": "旧书店", "en": "old bookshop"},
    },
    "key_concepts": [],
}

BASE_2GIRLS = ("masterpiece, best quality, very aesthetic, absurdres, 2girls, old bookshop, "
                "warm lamplight, wooden shelves, dusk outside, anime style")
CHAR1 = "girl, silver short hair, white shirt, dark apron, looking down"
CHAR2 = "girl, black long hair, navy trench coat, averted gaze"

RAW_NO_BLOCKS = "<<<PROMPT>>>\n" + BASE_2GIRLS + "\n<<<END>>>\n"
RAW_TWO_BLOCKS = (
    "<<<PROMPT>>>\n" + BASE_2GIRLS + "\n<<<END>>>\n"
    "<<<CHAR>>>\n" + CHAR1 + "\n<<<ENDCHAR>>>\n"
    "<<<CHAR>>>\n" + CHAR2 + "\n<<<ENDCHAR>>>\n"
)


# ── 纯函数 ──────────────────────────────────────────────────────────
def test_count_tag_characters():
    assert count_tag_characters("2girls, solo") == 2
    assert count_tag_characters("1girl") == 1
    assert count_tag_characters("3 others") == 3
    assert count_tag_characters("2 boys") == 2
    assert count_tag_characters("solo") == 1
    assert count_tag_characters("multiple girls") == 0
    assert count_tag_characters("no count here") == 0


def test_char_blocks_match_count():
    assert char_blocks_match_count("2girls", ["a", "b"])
    assert not char_blocks_match_count("2girls", ["a"])
    assert not char_blocks_match_count("2girls", [])
    # 人数认不出 → 放行
    assert char_blocks_match_count("a girl, a boy", [])


# ── 插件级 ──────────────────────────────────────────────────────────
class _FakeLLM:
    def __init__(self, raws):
        self.raws = list(raws)
        self.calls = 0

    def get_llm_config_from_db(self, llm_config_id):
        return {"id": llm_config_id or "fake", "provider": "fake", "model_name": "fake"}

    async def call_api(self, **kw):
        self.calls += 1
        raw = self.raws[min(self.calls - 1, len(self.raws) - 1)]
        return raw, "text", None


def _run(raws, monkeypatch):
    plugin = BlueprintToNovelAIPlugin()
    fake = _FakeLLM(raws)
    plugin.llm_client = fake
    monkeypatch.setattr(
        plugin, "skill_loader",
        type("SL", (), {"load_skill": staticmethod(lambda *a, **k: "skill body")})(),
    )
    out = asyncio.run(plugin.execute({
        "visual_blueprint": IR, "llm_config_id": "", "task_type": "txt2img",
    }, {}))
    return out, fake


def test_mismatch_triggers_retry_then_succeeds(monkeypatch):
    """第一次漏角色块 → 判不合格 → 重试拿到 2 块 → 正常交付。"""
    out, fake = _run([RAW_NO_BLOCKS, RAW_TWO_BLOCKS], monkeypatch)
    assert fake.calls == 2
    assert len(out["character_prompts"]) == 2


def test_persistent_mismatch_degrades_instead_of_failing(monkeypatch):
    """一直不齐 → 降级交付（不失败节点），但内容仍可用。"""
    out, fake = _run([RAW_NO_BLOCKS], monkeypatch)
    assert out["prompt"], "不该因为角色块不齐就交白卷"
    assert fake.calls >= 2
