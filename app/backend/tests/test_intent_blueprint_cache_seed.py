# backend/tests/test_intent_blueprint_cache_seed.py
# 片缓存主键（意图指纹）—— 纯函数级验证，零网络、零 DB。
#
# 要钉死的行为：
#   1. 同一意图 + 不同叙事文本 → 同一个缓存主键（这正是「补跑只重跑缺的片」的前提）
#   2. 不给 seed → 退回叙事哈希（旧行为，保持兼容）
#   3. 意图变了 / craft 改了 / 换模型了 → 主键必须变（不许拿旧稿糊弄）
import sys
from pathlib import Path

BACKEND = Path(__file__).parent.parent
PLUGINS = BACKEND.parent / "plugins"
for p in (str(BACKEND), str(PLUGINS)):
    if p not in sys.path:
        sys.path.insert(0, p)

from functional.visual_blueprint_system.intent_blueprint.plugin import (  # noqa: E402
    ALL_DIMS,
    SHARD_GROUPS,
    resolve_cache_key,
    shard_cache_key,
)

INTENT_A = "ip-1a2b3c4d"      # 页面算出的意图指纹（同一方案、同一意图、同一模型）
INTENT_B = "ip-9f8e7d6c"      # 换了意图/指令/参考图后算出的另一个指纹
NARR_1 = "黄昏的花海边，浅粉白短发少女穿黑色高领毛衣站在木栈道上，夕阳逆光勾出暖金色轮廓。"
NARR_2 = "黄昏的花海与木栈道，少女一头浅粉白的短发，黑色高领毛衣，逆光在她肩头描出金边。"
SKILL = "a1b2c3d4"
MODEL = "minimax-m3.1-flash-free"


class TestCacheKeySeed:
    def test_same_intent_different_narrative_same_key(self):
        """核心：发散每次给的叙事都不同，但同一意图必须落到同一个主键。"""
        assert NARR_1 != NARR_2
        k1 = resolve_cache_key(INTENT_A, NARR_1)
        k2 = resolve_cache_key(INTENT_A, NARR_2)
        assert k1 == k2

    def test_different_intent_different_key(self):
        assert resolve_cache_key(INTENT_A, NARR_1) != resolve_cache_key(INTENT_B, NARR_1)

    def test_without_seed_falls_back_to_narrative_hash(self):
        """不给 seed 时保持旧行为：叙事一变主键就变。"""
        assert resolve_cache_key("", NARR_1) != resolve_cache_key("", NARR_2)
        assert resolve_cache_key("", NARR_1) == resolve_cache_key("   ", NARR_1)

    def test_seed_is_trimmed(self):
        assert resolve_cache_key("  " + INTENT_A + "  ", NARR_1) == resolve_cache_key(INTENT_A, "")

    def test_key_is_stable_and_short(self):
        k = resolve_cache_key(INTENT_A, NARR_1)
        assert k == resolve_cache_key(INTENT_A, NARR_1)  # 幂等
        assert len(k) == 12 and all(c in "0123456789abcdef" for c in k)


class TestShardCacheKey:
    def _k(self, **over):
        base = dict(cache_key=resolve_cache_key(INTENT_A, NARR_1),
                    shard_name="light", dims=("lighting",),
                    skill_hash=SKILL, model=MODEL, effort="")
        base.update(over)
        return shard_cache_key(**base)

    def test_same_inputs_same_key(self):
        assert self._k() == self._k()

    def test_craft_change_invalidates(self):
        assert self._k() != self._k(skill_hash="ffffffff")

    def test_model_change_invalidates(self):
        assert self._k() != self._k(model="qwen3.5-9b")

    def test_effort_change_invalidates(self):
        assert self._k() != self._k(effort="high")

    def test_shard_and_dims_change_invalidates(self):
        assert self._k() != self._k(shard_name="scene", dims=("scene",))

    def test_every_shard_gets_distinct_key(self):
        keys = {shard_cache_key(resolve_cache_key(INTENT_A, NARR_1), n, d, SKILL, MODEL, "")
                for n, d in SHARD_GROUPS}
        assert len(keys) == len(SHARD_GROUPS)


class TestShardCoverage:
    def test_all_shards_cover_known_dims_without_dupes(self):
        covered = [d for _n, dims in SHARD_GROUPS for d in dims]
        assert len(covered) == len(set(covered)), "同一维度不许落在两片"
        assert set(covered) <= set(ALL_DIMS), "不许出现未定义维度"

    def test_lighting_is_its_own_shard(self):
        """lighting 是推理最重的一维，必须单独成片（否则会撞网关 ~120s 墙）。"""
        holder = [n for n, dims in SHARD_GROUPS if "lighting" in dims]
        assert holder == ["light"]
        light = dict(SHARD_GROUPS)["light"]
        assert light == ("lighting",)

    def test_shard_count(self):
        assert len(SHARD_GROUPS) == 6


class TestPluginWiring:
    """防回归：execute() 必须走 resolve_cache_key，不许再内联叙事哈希。"""

    def test_execute_uses_resolve_cache_key(self):
        src = (PLUGINS / "functional/visual_blueprint_system/intent_blueprint/plugin.py").read_text(encoding="utf-8")
        assert '_cache_key = resolve_cache_key(inputs.get("cache_seed") or "", narrative_text)' in src
        assert "shard_cache_key(_cache_key, shard_name, dims, _skill_hash, _model, _effort)" in src
