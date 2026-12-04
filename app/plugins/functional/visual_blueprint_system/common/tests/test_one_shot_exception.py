"""付费档「内容缺陷破例补一次」测试（假 LLM，零网络零扣费）

基类尝试循环（family_translator_base.execute）的硬语义：
- 付费档默认 attempts=1（一次定生死，防烧钱）
- 两类**内容缺陷**共享「破例补一次」的池子，谁先发生谁消费，一个节点最多补一次：
    1) 正文不合格（太短/只有质量栈/全是复述）→ 不补就直接失败
    2) 角色块数与人数 tag 不齐 → 画面必然少人/多人
- 廉价档仍按原 attempts（1+4）走，行为不变
- 报错口径用**实际发起次数**（tried），不许拿 attempts 编数
"""

import asyncio
import sys
from pathlib import Path

import pytest

_REPO = Path(__file__).resolve().parents[5]  # 仓库根
for _p in (_REPO, _REPO / "app" / "plugins", _REPO / "app" / "backend"):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

from app.plugins.functional.visual_blueprint_system.blueprint_to_tsubaki.plugin import (  # noqa: E402
    BlueprintToTsubakiPlugin,
)
from app.plugins.functional.visual_blueprint_system.blueprint_to_novelai.plugin import (  # noqa: E402
    BlueprintToNovelAIPlugin,
)

IR = {
    "meta": {"source_type": "intent", "task_mode": "general", "language": "zh"},
    "dimension_narratives": {
        "director_notes": {"cn": "黄昏的旧书店，两个成年女性隔着书架对望", "en": ""},
        "character": {"cn": "银发短发的店员；黑长发的客人", "en": ""},
        "scene": {"cn": "旧书店内部，木质书架，暖黄灯光", "en": ""},
    },
    "key_concepts": [],
}

NARRATIVE = "黄昏的旧书店。银发短发的店员把书放到黑长发客人手边，谁都没有先开口。"

GOOD = (
    "A black-haired woman in her late twenties stands in an old bookshop at dusk, warm lamplight "
    "from a single desk lamp tracing the edge of her shoulder, medium shot from slightly below, "
    "crisp clean anime linework with muted warm palette."
)
JUNK = "..."  # 真实事故原型：模型第 1 格只吐了 5 个字

SKILL_STUB = type("SL", (), {"load_skill": staticmethod(lambda *a, **k: "skill body")})()


class _ScriptedLLM:
    """按脚本逐次回话的假 LLM 客户端；记录每次拿到的配置与调用数。"""

    def __init__(self, scripts, provider="opencode", model="deepseek-v4.1"):
        self._scripts = list(scripts)
        self.calls = 0
        self._provider = provider
        self._model = model

    def get_llm_config_from_db(self, _id):
        return {"provider": self._provider, "model": self._model}

    def get_llm_config_options(self):
        return []

    def get_default_llm_config_id(self):
        return "1"

    async def call_api(self, **_kw):
        self.calls += 1
        return self._scripts.pop(0) if self._scripts else JUNK, "text", None


def _run_tsubaki(scripts, ctx=None, model="deepseek-v4.1"):
    p = BlueprintToTsubakiPlugin()
    fake = _ScriptedLLM(scripts, model=model)
    p.llm_client = fake
    p.skill_loader = SKILL_STUB
    out = asyncio.run(p.execute({"visual_blueprint": IR}, ctx or {}))
    return fake, out


def test_paid_junk_gets_one_extra_attempt():
    """付费档正文不合格 → 破例补一次：第 2 次给了合格正文就交付，不再多烧。"""
    fake, out = _run_tsubaki([JUNK, GOOD])
    assert fake.calls == 2, "付费档正文不合格只允许补一次（1+1=2 次调用）"
    assert out["prompt"] == GOOD


def test_paid_junk_pool_exhausted_reports_true_count():
    """两次变体都不合格：池子只够补一次（变体1用掉），变体2不再补；报错写实际次数 3。"""
    fake, out = _run_tsubaki([JUNK], ctx={"narrative_text": NARRATIVE})
    assert fake.calls == 3, f"变体1补一次(2) + 变体2一次(1) = 3，实际 {fake.calls}"
    msg = out["safety_report"]["message"]
    assert "连续 3 次" in msg, f"报错口径必须写实际发起次数：{msg}"


def test_free_tier_unaffected():
    """廉价档（model 带 free）行为不变：按 1+4 重试，第 5 次给合格正文即交付。"""
    fake, out = _run_tsubaki([JUNK, JUNK, JUNK, JUNK, GOOD], model="qwen-free")
    assert fake.calls == 5
    assert out["prompt"] == GOOD


def test_char_block_exception_still_fires():
    """角色块数与人数 tag 不齐（重构 elif 后）破例照常：补一次后降级交付，共 2 次调用。"""
    base = ("masterpiece, best quality, very aesthetic, absurdres, 2girls, side-by-side, "
            "old bookshop, wooden shelves, warm lamplight, dusk outside, anime style")
    raw = f"<<<PROMPT>>>\n{base}\n<<<END>>>\n<<<CHAR>>>\n{GOOD}\n<<<ENDCHAR>>>"
    p = BlueprintToNovelAIPlugin()
    fake = _ScriptedLLM([raw, raw])
    p.llm_client = fake
    p.skill_loader = SKILL_STUB
    out = asyncio.run(p.execute({
        "visual_blueprint": IR, "llm_config_id": "", "task_type": "txt2img",
    }, {}))
    assert fake.calls == 2, f"角色块缺失破例只补一次：1+1=2，实际 {fake.calls}"
    flat = out["prompt"]
    assert "2girls" in flat and GOOD in flat, "降级交付正文 = base + 已有角色块"
