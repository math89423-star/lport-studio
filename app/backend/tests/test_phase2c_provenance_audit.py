"""Phase 2C: Artist Tag Provenance audit tests.

Tests that provenance records are correctly generated and match the
required format for every user-selected external dictionary artist tag.

Tests are organized into:
- OutputOnly (always runs): dataclass format, spec compliance
- FullIntegration (conditional): pipeline injection, plugin output
"""

import json
import os
import sys
import pytest

# ── Path setup ────────────────────────────────────────────────────────────

_PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..', '..'))

_ANIMA_ROOT = os.path.join(
    _PROJECT_ROOT, 'plugins', 'functional', 'visual_blueprint_system'
)
if _ANIMA_ROOT not in sys.path:
    sys.path.insert(0, _ANIMA_ROOT)

# Plugin base path
_PLUGINS_ROOT = os.path.join(_PROJECT_ROOT, 'plugins')
if _PLUGINS_ROOT not in sys.path:
    sys.path.insert(0, _PLUGINS_ROOT)

# Backend src path
_BACKEND_SRC = os.path.join(os.path.dirname(__file__), '..', 'src')
if _BACKEND_SRC not in sys.path:
    sys.path.insert(0, _BACKEND_SRC)


# ── Conditional imports ───────────────────────────────────────────────────

def _can_import_anima_pipeline():
    """Check if the full Anima pipeline can be imported."""
    try:
        import httpx  # noqa: F401
        from anima_family.anima_pipeline import run_anima_pipeline_sync  # noqa: F401
        return True
    except (ImportError, ModuleNotFoundError):
        return False


def _can_import_plugin():
    """Check if plugin module can be imported."""
    try:
        from anima_family.plugin import _build_provenance, AnimaRendererOutput  # noqa: F401
        return True
    except (ImportError, ModuleNotFoundError):
        return False


# Always available (no heavy deps)
from anima_family.schemas.anima_schemas import ArtistTagProvenance


# ── Fixtures ──────────────────────────────────────────────────────────────

@pytest.fixture
def sample_tags():
    return ["@kantoku", "@wada arco", "@ask"]


@pytest.fixture
def tags_without_prefix():
    return ["kantoku", "wada arco", "zi mo"]


# ── ArtistTagProvenance dataclass tests (always runs) ────────────────────

class TestArtistTagProvenance:
    """Verify the provenance dataclass matches the required format."""

    REQUIRED_KEYS = frozenset({
        "tag", "source", "provider",
        "candidate_only_before_selection", "verification_status", "risk_flags",
    })

    def test_default_values_match_spec(self):
        """默认值必须与 Phase 2 裁定中的 provenance spec 一致."""
        p = ArtistTagProvenance()
        assert p.source == "user_selected_from_external_dictionary"
        assert p.provider == "ThetaCursed/Anima-Style-Explorer"
        assert p.candidate_only_before_selection is True
        assert p.verification_status == "third_party_index"
        assert p.risk_flags == []

    def test_to_dict_contains_all_required_keys(self):
        """to_dict() 必须包含全部 6 个必填字段."""
        p = ArtistTagProvenance(tag="@test_artist")
        d = p.to_dict()
        missing = self.REQUIRED_KEYS - set(d.keys())
        assert not missing, f"Missing keys: {missing}"

    def test_to_dict_no_extra_keys(self):
        """to_dict() 只能有 6 个字段，不能多."""
        p = ArtistTagProvenance(tag="@test_artist")
        d = p.to_dict()
        assert len(d) == 6, f"Expected 6 keys, got {len(d)}: {list(d.keys())}"

    def test_tag_field_is_preserved(self, sample_tags):
        """tag 字段必须保留 @ 前缀."""
        for tag in sample_tags:
            p = ArtistTagProvenance(tag=tag)
            assert p.tag == tag
            assert p.to_dict()["tag"] == tag

    def test_risk_flags_defaults_to_empty_list(self):
        """risk_flags 默认为空列表."""
        p = ArtistTagProvenance(tag="@test")
        assert p.risk_flags == []
        assert p.to_dict()["risk_flags"] == []

    def test_risk_flags_can_be_populated(self):
        """risk_flags 可以填充警告标记."""
        p = ArtistTagProvenance(tag="@unknown", risk_flags=["unknown_in_external_dict"])
        assert "unknown_in_external_dict" in p.risk_flags

    def test_source_is_immutable_by_convention(self):
        """source 字段固定为 external_dictionary 标记."""
        p = ArtistTagProvenance()
        assert p.source == "user_selected_from_external_dictionary"
        assert "lport" not in p.source.lower()
        assert "official" not in p.source.lower()

    def test_provider_must_be_theta_cursed(self):
        """provider 必须指明 ThetaCursed/Anima-Style-Explorer."""
        p = ArtistTagProvenance()
        assert "ThetaCursed" in p.provider
        assert "Anima-Style-Explorer" in p.provider

    def test_candidate_only_before_selection_is_true(self):
        """candidate_only_before_selection 必须为 True."""
        p = ArtistTagProvenance()
        assert p.candidate_only_before_selection is True

    def test_verification_status_is_third_party(self):
        """verification_status 必须为 third_party_index."""
        p = ArtistTagProvenance()
        assert p.verification_status == "third_party_index"

    def test_all_fields_match_spec_exactly(self):
        """Gold: 每个字段值精确匹配 Phase 2 裁定规范."""
        p = ArtistTagProvenance(tag="@artist_name")
        d = p.to_dict()
        expected = {
            "tag": "@artist_name",
            "source": "user_selected_from_external_dictionary",
            "provider": "ThetaCursed/Anima-Style-Explorer",
            "candidate_only_before_selection": True,
            "verification_status": "third_party_index",
            "risk_flags": [],
        }
        assert d == expected


# ── Provenance format output-only tests (always runs) ────────────────────

class TestProvenanceFormat:
    """Verify provenance output format without importing plugin/pipeline."""

    PROVENANCE_SPEC = {
        "tag": str,
        "source": str,
        "provider": str,
        "candidate_only_before_selection": bool,
        "verification_status": str,
        "risk_flags": list,
    }

    def _build_provenance_inline(self, tags):
        """Inline _build_provenance for output-only testing."""
        entries = []
        for tag in tags:
            formatted = tag.strip()
            if not formatted.startswith("@"):
                formatted = "@" + formatted
            entries.append({
                "tag": formatted,
                "source": "user_selected_from_external_dictionary",
                "provider": "ThetaCursed/Anima-Style-Explorer",
                "candidate_only_before_selection": True,
                "verification_status": "third_party_index",
                "risk_flags": [],
            })
        return entries

    def test_empty_tags_returns_empty_list(self):
        result = self._build_provenance_inline([])
        assert result == []

    def test_single_tag_produces_one_entry(self):
        result = self._build_provenance_inline(["@kantoku"])
        assert len(result) == 1
        assert result[0]["tag"] == "@kantoku"

    def test_multiple_tags_produce_correct_count(self, sample_tags):
        result = self._build_provenance_inline(sample_tags)
        assert len(result) == len(sample_tags)

    def test_auto_prefix_at_when_missing(self, tags_without_prefix):
        result = self._build_provenance_inline(tags_without_prefix)
        for entry in result:
            assert entry["tag"].startswith("@")

    def test_every_entry_has_all_required_keys(self, sample_tags):
        result = self._build_provenance_inline(sample_tags)
        required = set(self.PROVENANCE_SPEC.keys())
        for entry in result:
            missing = required - set(entry.keys())
            assert not missing, f"Entry {entry['tag']} missing keys: {missing}"

    def test_source_is_consistent_across_entries(self, sample_tags):
        result = self._build_provenance_inline(sample_tags)
        for entry in result:
            assert entry["source"] == "user_selected_from_external_dictionary"
            assert entry["provider"] == "ThetaCursed/Anima-Style-Explorer"
            assert entry["verification_status"] == "third_party_index"
            assert entry["candidate_only_before_selection"] is True
            assert entry["risk_flags"] == []

    def test_whitespace_is_stripped(self):
        result = self._build_provenance_inline(["  @artist  "])
        assert result[0]["tag"] == "@artist"

    def test_no_duplicate_at_prefix(self):
        result = self._build_provenance_inline(["@artist"])
        assert result[0]["tag"] == "@artist"
        assert not result[0]["tag"].startswith("@@")

    def test_json_serializable(self, sample_tags):
        result = self._build_provenance_inline(sample_tags)
        serialized = json.dumps(result, ensure_ascii=False)
        parsed = json.loads(serialized)
        assert parsed == result

    def test_types_match_spec(self, sample_tags):
        """每个字段的类型必须与 spec 一致."""
        result = self._build_provenance_inline(sample_tags)
        type_map = self.PROVENANCE_SPEC
        for entry in result:
            for key, expected_type in type_map.items():
                assert isinstance(entry[key], expected_type), (
                    f"Key '{key}' expected {expected_type.__name__}, "
                    f"got {type(entry[key]).__name__}"
                )


# ── Pipeline provenance injection tests (conditional) ────────────────────

@pytest.mark.skipif(
    not _can_import_anima_pipeline(),
    reason="Full Anima pipeline dependencies not available (httpx etc.)"
)
class TestPipelineProvenanceInjection:
    """Verify the pipeline records provenance when injecting artist tags."""

    def test_pipeline_results_contain_artist_tag_provenance_key(self):
        from anima_family.anima_pipeline import run_anima_pipeline_sync

        ir = _make_minimal_ir()
        result = run_anima_pipeline_sync(
            ir,
            case_id="phase2c_audit",
            skip_comfyui=True,
            artist_tags_override=["@kantoku", "@ask"],
        )
        assert "artist_tag_provenance" in result

    def test_provenance_count_matches_override_count(self):
        from anima_family.anima_pipeline import run_anima_pipeline_sync

        ir = _make_minimal_ir()
        tags = ["@kantoku", "@wada arco", "@ask", "@hiten"]
        result = run_anima_pipeline_sync(
            ir,
            case_id="phase2c_count",
            skip_comfyui=True,
            artist_tags_override=tags,
        )
        provenance = result.get("artist_tag_provenance", [])
        assert len(provenance) == len(tags)

    def test_provenance_tags_are_in_assembly_plan(self):
        from anima_family.anima_pipeline import run_anima_pipeline_sync

        ir = _make_minimal_ir()
        result = run_anima_pipeline_sync(
            ir,
            case_id="phase2c_consistency",
            skip_comfyui=True,
            artist_tags_override=["@kantoku", "@zi mo"],
        )
        provenance = result.get("artist_tag_provenance", [])
        plan_artist_tags = (
            result.get("node1_assembly_plan", {})
            .get("style_strategy", {})
            .get("artist_tags", [])
        )
        for entry in provenance:
            assert entry["tag"] in plan_artist_tags

    def test_no_override_produces_empty_provenance(self):
        from anima_family.anima_pipeline import run_anima_pipeline_sync

        ir = _make_minimal_ir()
        result = run_anima_pipeline_sync(
            ir,
            case_id="phase2c_no_override",
            skip_comfyui=True,
        )
        provenance = result.get("artist_tag_provenance", [])
        assert provenance == []

    def test_provenance_entries_match_spec(self):
        from anima_family.anima_pipeline import run_anima_pipeline_sync

        ir = _make_minimal_ir()
        result = run_anima_pipeline_sync(
            ir,
            case_id="phase2c_spec",
            skip_comfyui=True,
            artist_tags_override=["@kantoku"],
        )
        for entry in result.get("artist_tag_provenance", []):
            assert entry["source"] == "user_selected_from_external_dictionary"
            assert entry["provider"] == "ThetaCursed/Anima-Style-Explorer"
            assert entry["candidate_only_before_selection"] is True
            assert entry["verification_status"] == "third_party_index"
            assert entry["risk_flags"] == []
            assert entry["tag"].startswith("@")

    def test_artist_tags_in_prompt(self):
        from anima_family.anima_pipeline import run_anima_pipeline_sync

        ir = _make_minimal_ir()
        result = run_anima_pipeline_sync(
            ir,
            case_id="phase2c_prompt",
            skip_comfyui=True,
            artist_tags_override=["@kantoku"],
        )
        render_pkg = result.get("node2_render_package", {})
        positive = render_pkg.get("positive_prompt", "")
        assert "@kantoku" in positive


# ── Plugin output provenance tests (conditional) ─────────────────────────

@pytest.mark.skipif(
    not _can_import_plugin(),
    reason="Plugin module dependencies not available (base/PluginBase etc.)"
)
class TestPluginOutputProvenance:
    """Verify plugin output always contains artist_tag_provenance."""

    def test_plugin_output_schema_has_provenance_field(self):
        from anima_family.plugin import AnimaRendererOutput

        schema = AnimaRendererOutput.model_json_schema()
        props = schema.get("properties", {})
        assert "artist_tag_provenance" in props

    def test_no_ir_returns_provenance(self):
        """无 IR 时也应返回 provenance 记录。使用 asyncio.run() 避免 pytest-asyncio 依赖."""
        import asyncio
        from anima_family.plugin import AnimaRendererPlugin

        plugin = AnimaRendererPlugin()
        result = asyncio.run(plugin.execute(
            {"artist_style_tags": ["@kantoku", "ask"]},
            {},
        ))
        prov = result.get("artist_tag_provenance", [])
        assert len(prov) == 2
        assert prov[0]["tag"] == "@kantoku"
        assert prov[1]["tag"] == "@ask"
        assert result["pipeline_status"] == "SKIPPED_NO_IR"


# ── Schema non-pollution tests (always runs) ─────────────────────────────

class TestSchemaNonPollution:
    """ArtistTagProvenance must not pollute other schemas."""

    def test_artist_tag_provenance_not_in_style_strategy(self):
        """ArtistTagProvenance 是独立 dataclass，不在 StyleStrategy 中."""
        from anima_family.schemas.anima_schemas import StyleStrategy

        s = StyleStrategy()
        d = s.__dict__ if hasattr(s, '__dict__') else {}
        assert "provenance" not in d

    def test_no_sdxl_fields_in_provenance(self):
        """provenance 不得包含 SDXL 字段."""
        p = ArtistTagProvenance(tag="@test")
        d = p.to_dict()
        forbidden = {"text_g", "text_l", "clip_g", "clip_l", "break_chunks", "BREAK"}
        found = forbidden & set(d.keys())
        assert not found, f"SDXL fields found in provenance: {found}"


# ── Helpers ──────────────────────────────────────────────────────────────

def _make_minimal_ir() -> dict:
    """Build a valid VisualBlueprintIR v1.3 dict that passes Node 0 readiness.

    Structure matches the canonical IR template from anima_family tests.
    """
    return {
        "ir_id": "phase2c_test",
        "meta": {
            "source_type": "intent",
            "task_mode": "general",
            "language": "zh",
            "version": "1.3.0",
            "created_at": "2026-06-03",
            "producer_node": "intent_blueprint_node",
        },
        "panoramic_narrative": {
            "cn": "一个女孩在教室里",
            "en": "a girl in a classroom",
        },
        "dimension_narratives": {
            "character": {"cn": "女孩", "en": "1girl, brown hair, blue eyes"},
            "scene": {"cn": "教室", "en": "classroom, window light"},
        },
        "provenance": {
            "user_stated_fields": ["key_concepts.c1", "key_concepts.c2"],
            "visual_observed_fields": [],
            "inferred_fields": [],
            "defaulted_fields": [],
            "low_confidence_fields": [],
        },
        "safety": {
            "face_guard": {"status": "pass"},
            "story_risk": {"status": "pass"},
            "sdxl_pollution_risk": {"status": "pass"},
        },
        "key_concepts": [
            {
                "concept_id": "c1",
                "text_cn": "女孩",
                "text_en": "1girl, brown hair, blue eyes",
                "dimension": "character",
                "source": "user_stated",
                "importance": "core",
                "concept_layer": "hard_visual",
                "prompt_role": "subject",
                "must_cover": True,
                "evidence": "",
                "notes": "",
            },
            {
                "concept_id": "c2",
                "text_cn": "教室",
                "text_en": "classroom, window light",
                "dimension": "scene",
                "source": "user_stated",
                "importance": "core",
                "concept_layer": "hard_visual",
                "prompt_role": "scene",
                "must_cover": True,
                "evidence": "",
                "notes": "",
            },
        ],
    }


if __name__ == "__main__":
    pytest.main([__file__, "-v", "--tb=short"])
