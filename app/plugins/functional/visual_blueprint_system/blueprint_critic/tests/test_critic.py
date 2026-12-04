"""测试 Blueprint Critic 核心解析与校验逻辑

验证 critic_builder.py 的 JSON 提取、结构完整性校验、Pydantic schema 校验。
"""

import json

import pytest

from app.plugins.functional.visual_blueprint_system.blueprint_critic.core.critic_builder import (
    _extract_json,
    _collect_keys,
    _validate_structural_integrity,
    build_critic_output,
)


# =============================================================================
# Fixtures
# =============================================================================

@pytest.fixture
def sample_ir():
    return {
        "meta": {
            "source_type": "intent",
            "task_mode": "general",
            "language": "zh",
            "version": "1.0.0",
            "created_at": "2026-05-18T00:00:00Z",
            "producer_node": "intent_blueprint_node",
        },
        "panoramic_narrative": {"cn": "测试叙事", "en": "test narrative"},
        "dimension_narratives": {
            "entity_count": {"cn": "单人", "en": "single"},
            "character": {"cn": "", "en": ""},
            "composition": {"cn": "", "en": ""},
            "pose": {"cn": "", "en": ""},
            "outfit": {"cn": "", "en": ""},
            "scene": {"cn": "", "en": ""},
            "lighting": {"cn": "", "en": ""},
            "style": {"cn": "", "en": ""},
            "director_notes": {"cn": "", "en": ""},
        },
        "fact_card": None,
        "provenance": {
            "user_stated_fields": [],
            "visual_observed_fields": [],
            "inferred_fields": [],
            "defaulted_fields": [],
            "low_confidence_fields": [],
        },
        "safety": {
            "face_guard": {"status": "pass", "issues": []},
            "blur_scope_guard": {"status": "pass", "issues": []},
            "story_risk": {"status": "pass", "terms": []},
            "sdxl_pollution_risk": {"status": "pass", "terms": []},
        },
        "model_targets": {"cloud": None, "flux": None, "sdxl": None},
    }


@pytest.fixture
def schemas_module():
    import app.plugins.functional.visual_blueprint_system.blueprint_critic.schemas as m
    return m


# =============================================================================
# _extract_json
# =============================================================================

class TestExtractJson:
    def test_pure_json(self):
        result = _extract_json('{"a": 1}')
        assert result == {"a": 1}

    def test_markdown_fence(self):
        result = _extract_json('```json\n{"b": 2}\n```')
        assert result == {"b": 2}

    def test_markdown_fence_no_lang(self):
        result = _extract_json('```\n{"c": 3}\n```')
        assert result == {"c": 3}

    def test_embedded_json(self):
        result = _extract_json('some text {"d": 4} more text')
        assert result == {"d": 4}

    def test_invalid_json_raises(self):
        with pytest.raises(ValueError, match="有效的 JSON"):
            _extract_json("not json at all")

    def test_incomplete_json_raises(self):
        with pytest.raises(ValueError, match="有效的 JSON"):
            _extract_json('{"incomplete": ')


# =============================================================================
# _collect_keys
# =============================================================================

class TestCollectKeys:
    def test_flat_dict(self):
        keys = _collect_keys({"a": 1, "b": 2})
        assert keys == {"a", "b"}

    def test_nested_dict(self):
        keys = _collect_keys({"a": {"b": 1, "c": 2}, "d": 3})
        assert "a" in keys
        assert "a.b" in keys
        assert "a.c" in keys
        assert "d" in keys

    def test_list_in_dict(self):
        keys = _collect_keys({"items": [{"name": "x"}, {"name": "y"}]})
        assert "items" in keys
        assert "items[0]" in keys
        assert "items[0].name" in keys
        assert "items[1].name" in keys

    def test_empty_dict(self):
        keys = _collect_keys({})
        assert keys == set()


# =============================================================================
# _validate_structural_integrity
# =============================================================================

class TestStructuralIntegrity:
    def test_identical_structure(self):
        issues = _validate_structural_integrity({"a": 1, "b": {"c": 2}}, {"a": 1, "b": {"c": 2}})
        assert issues == []

    def test_added_key(self):
        issues = _validate_structural_integrity({"a": 1, "b": 2}, {"a": 1})
        assert len(issues) == 1
        assert "b" in issues[0]

    def test_removed_key(self):
        issues = _validate_structural_integrity({"a": 1}, {"a": 1, "b": 2})
        assert len(issues) == 1
        assert "b" in issues[0]

    def test_added_nested_key(self):
        issues = _validate_structural_integrity(
            {"a": {"b": 1, "c": 2}}, {"a": {"b": 1}}
        )
        assert len(issues) == 1
        assert "a.c" in issues[0]

    def test_value_changes_allowed(self):
        """值改变不应报结构问题。"""
        issues = _validate_structural_integrity(
            {"a": "changed_value"}, {"a": "original_value"}
        )
        assert issues == []


# =============================================================================
# build_critic_output
# =============================================================================

class TestBuildCriticOutput:
    def test_valid_response(self, sample_ir, schemas_module):
        llm_response = json.dumps({
            "visual_blueprint": sample_ir,
            "critic_report": {
                "summary": {"total_issues": 1, "spatial_logic": 1, "anatomy": 0, "context": 0, "vocab_elevation": 0},
                "issues": [{
                    "dimension": "spatial_logic",
                    "severity": "error",
                    "field_path": "dimension_narratives.pose.cn",
                    "original": "站立",
                    "corrected": "站立",
                    "reason": "test",
                }],
                "vocab_elevations": [],
                "errors": [],
            },
        }, ensure_ascii=False)

        corrected, report = build_critic_output(llm_response, sample_ir, schemas_module)
        assert corrected == sample_ir
        assert report["summary"]["total_issues"] == 1

    def test_missing_visual_blueprint(self, sample_ir, schemas_module):
        llm_response = json.dumps({"critic_report": {}})
        corrected, report = build_critic_output(llm_response, sample_ir, schemas_module)
        assert corrected is sample_ir
        assert len(report["errors"]) == 1
        assert "visual_blueprint" in report["errors"][0]

    def test_parse_error_graceful_degradation(self, sample_ir, schemas_module):
        corrected, report = build_critic_output("not json", sample_ir, schemas_module)
        assert corrected is sample_ir
        assert len(report["errors"]) == 1
        assert "JSON 解析失败" in report["errors"][0]

    def test_structural_drift_detected(self, sample_ir, schemas_module):
        """LLM 返回的 IR 多了 key → 降级回原始 IR。"""
        bad_ir = dict(sample_ir)
        bad_ir["extra_key"] = "should not exist"
        llm_response = json.dumps({
            "visual_blueprint": bad_ir,
            "critic_report": {"summary": {}, "issues": [], "vocab_elevations": [], "errors": []},
        }, ensure_ascii=False)

        corrected, report = build_critic_output(llm_response, sample_ir, schemas_module)
        assert corrected is sample_ir
        assert any("extra_key" in e for e in report["errors"])

    def test_markdown_wrapped_response(self, sample_ir, schemas_module):
        """LLM 返回 markdown 包裹的 JSON 也能解析。"""
        inner = json.dumps({
            "visual_blueprint": sample_ir,
            "critic_report": {
                "summary": {"total_issues": 0},
                "issues": [],
                "vocab_elevations": [],
                "errors": [],
            },
        }, ensure_ascii=False)
        corrected, report = build_critic_output(f"```json\n{inner}\n```", sample_ir, schemas_module)
        assert corrected == sample_ir
        assert len(report["errors"]) == 0

    def test_no_changes_response(self, sample_ir, schemas_module):
        """LLM 判定无问题应返回原始 IR。"""
        llm_response = json.dumps({
            "visual_blueprint": sample_ir,
            "critic_report": {
                "summary": {"total_issues": 0, "spatial_logic": 0, "anatomy": 0, "context": 0, "vocab_elevation": 0},
                "issues": [],
                "vocab_elevations": [],
                "errors": [],
            },
        }, ensure_ascii=False)

        corrected, report = build_critic_output(llm_response, sample_ir, schemas_module)
        assert corrected == sample_ir
        assert report["summary"]["total_issues"] == 0
