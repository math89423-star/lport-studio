"""
migrate_card / validate_asset_card 专项单测
验证 v1.0→v1.1 迁移 + 分型校验 + architecture_family 归一化
"""
import sys
import os
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from src.domain.assets.asset_card import (
    migrate_card, validate_asset_card, _sanitize_architecture_family,
    normalize_architecture_family, ArchitectureFamily,
    CheckpointCard, LoraCard,
)


class FakeLogger:
    def __init__(self):
        self.warnings = []

    def warning(self, msg):
        self.warnings.append(msg)


# ─── 5a-1: v1.0 LoRA 旧格式 → v1.1 ──────────────────────────────────

def test_migrate_v1_0_lora_to_v1_1():
    old = {
        "schema_version": "v1.0",
        "asset_type": "lora",
        "filename": "raiden_shogun_v2.safetensors",
        "display_name": "雷电将军 v2",
        "architecture": {"family": "sdxl"},
        "semantic": {"role": "character"},
        "triggers": {
            "primary": "raiden_shogun",
            "secondary": ["raiden", "shogun"],
        },
    }

    result = migrate_card(old)

    assert result["schema_version"] == "v1.1"
    assert result["asset_type"] == "lora"
    assert result["architecture_family"] == "sdxl"
    assert result["semantic_role"] == "character"
    assert result["primary_trigger"] == "raiden_shogun"
    assert result["alternative_triggers"] == ["raiden", "shogun"]
    assert result["trigger_mode"] == "explicit"
    assert result["trigger_placement"] == "both"
    assert result["concept_tags"] == []

    # 可被 Pydantic 校验
    card = validate_asset_card(result)
    assert isinstance(card, LoraCard)


# ─── 5a-2: v1.0 checkpoint 旧格式 → v1.1 ────────────────────────────

def test_migrate_v1_0_checkpoint_to_v1_1():
    old = {
        "schema_version": "v1.0",
        "asset_type": "checkpoint",
        "filename": "animagineXL_v31.safetensors",
        "display_name": "Animagine XL v3.1",
        "architecture": {"family": "sdxl", "base_model": "Animagine XL"},
    }

    result = migrate_card(old)

    assert result["schema_version"] == "v1.1"
    assert result["asset_type"] == "checkpoint"
    assert result["architecture_family"] == "sdxl"
    assert result["base_model"] == "Animagine XL"

    # 不应出现 LoRA 字段
    assert "primary_trigger" not in result
    assert "semantic_role" not in result
    assert "trigger_mode" not in result

    card = validate_asset_card(result)
    assert isinstance(card, CheckpointCard)


# ─── 5a-3: v1.1 格式 → 幂等 ─────────────────────────────────────────

def test_migrate_v1_1_idempotent():
    v1_1 = {
        "schema_version": "v1.1",
        "asset_type": "lora",
        "filename": "test.safetensors",
        "display_name": "Test",
        "architecture_family": "sdxl",
        "compatible_with": [],
        "semantic_role": "style",
        "primary_trigger": "test_style",
        "alternative_triggers": [],
        "concept_tags": ["painterly"],
        "trigger_mode": "explicit",
        "trigger_placement": "both",
    }

    result = migrate_card(v1_1)

    assert result["primary_trigger"] == "test_style"
    assert result["trigger_mode"] == "explicit"
    assert result["concept_tags"] == ["painterly"]

    card = validate_asset_card(result)
    assert isinstance(card, LoraCard)


# ─── 5a-4: architecture_family 语义归一化 ─────────────────────────

def test_sanitize_architecture_family_normalizes_known_value():
    """已知值（大小写变体）→ 标准枚举值"""
    logger = FakeLogger()
    migrated = {
        "schema_version": "v1.1",
        "asset_type": "checkpoint",
        "filename": "test.safetensors",
        "architecture_family": "SDXL",
        "base_model": None,
    }

    _sanitize_architecture_family(migrated, logger)

    assert migrated["architecture_family"] == "sdxl"
    # normalize_architecture_family("SDXL") → "sdxl" (different from input), logger.warning
    assert len(logger.warnings) == 1


def test_sanitize_architecture_family_normalizes_to_other():
    """完全未知的值 → other（不静默保留，不导致校验失败）"""
    logger = FakeLogger()
    migrated = {
        "schema_version": "v1.1",
        "asset_type": "checkpoint",
        "filename": "test.safetensors",
        "architecture_family": "flux_dev",
        "base_model": "Some Model",
    }

    _sanitize_architecture_family(migrated, logger)

    assert migrated["architecture_family"] == "other"
    assert migrated["base_model"] == "Some Model"
    assert len(logger.warnings) == 1


def test_sanitize_architecture_family_preserves_valid():
    logger = FakeLogger()
    migrated = {
        "schema_version": "v1.1",
        "asset_type": "lora",
        "filename": "test.safetensors",
        "architecture_family": "sdxl",
        "base_model": None,
    }

    _sanitize_architecture_family(migrated, logger)

    assert migrated["architecture_family"] == "sdxl"
    assert migrated["base_model"] is None
    # 值未变化，不产生 warning
    assert len(logger.warnings) == 0


def test_sanitize_architecture_family_handles_none():
    """空值原样保留"""
    logger = FakeLogger()
    migrated = {
        "schema_version": "v1.1",
        "asset_type": "checkpoint",
        "filename": "test.safetensors",
        "architecture_family": None,
    }

    _sanitize_architecture_family(migrated, logger)
    assert migrated["architecture_family"] is None
    assert len(logger.warnings) == 0


# ─── 5a-5: normalize_architecture_family 单元测试 ──────────────────

def test_normalize_sdxl_variants():
    assert normalize_architecture_family("SDXL 1.0") == "sdxl"
    assert normalize_architecture_family("SDXL Lightning") == "sdxl"
    assert normalize_architecture_family("SDXL Hyper") == "sdxl"
    assert normalize_architecture_family("SDXL Distilled") == "sdxl"
    assert normalize_architecture_family("SDXL Turbo") == "sdxl"


def test_normalize_flux_variants():
    assert normalize_architecture_family("Flux.1 Dev") == "flux1_dev"
    assert normalize_architecture_family("Flux.1 D") == "flux1_dev"
    assert normalize_architecture_family("Flux.1 Schnell") == "flux1_schnell"
    assert normalize_architecture_family("Flux.1 S") == "flux1_schnell"
    assert normalize_architecture_family("Flux.2 D") == "flux2_dev"
    assert normalize_architecture_family("Flux Dev") == "flux1_dev"


def test_normalize_flux_subtypes():
    assert normalize_architecture_family("Flux.1 Kontext") == "flux1_kontext"
    assert normalize_architecture_family("Flux.1 Krea") == "flux1_krea"
    assert normalize_architecture_family("Flux.2 Klein 4B") == "flux2_klein_4b"
    assert normalize_architecture_family("Flux.2 Klein 9B") == "flux2_klein_9b"


def test_normalize_sd_variants():
    assert normalize_architecture_family("SD 1.5") == "sd15"
    assert normalize_architecture_family("SD1.5") == "sd15"
    assert normalize_architecture_family("SD 2.1") == "sd2"
    assert normalize_architecture_family("SD 2.1 Unclip") == "sd2"
    assert normalize_architecture_family("SD 3") == "sd3"
    assert normalize_architecture_family("SD3.5 Large") == "sd35"
    assert normalize_architecture_family("SD 3.5") == "sd35"


def test_normalize_anime_ecosystem():
    assert normalize_architecture_family("Pony") == "pony"
    assert normalize_architecture_family("Pony V6") == "pony"
    assert normalize_architecture_family("Illustrious") == "illustrious"
    assert normalize_architecture_family("Illustrious XL") == "illustrious"
    assert normalize_architecture_family("NoobAI") == "noobai"
    assert normalize_architecture_family("Animagine") == "animagine"
    assert normalize_architecture_family("Animagine XL V3.1") == "animagine"


def test_normalize_new_models():
    assert normalize_architecture_family("Anima") == "anima"
    assert normalize_architecture_family("Qwen Image") == "qwen_image"
    assert normalize_architecture_family("HiDream") == "hidream"
    assert normalize_architecture_family("Hunyuan") == "hunyuan_image"
    assert normalize_architecture_family("Kolors") == "kolors"
    assert normalize_architecture_family("PixArt") == "pixart"
    assert normalize_architecture_family("PixArt Sigma") == "pixart"
    assert normalize_architecture_family("Playground v2.5") == "playground"


def test_normalize_legacy_alias():
    """sdxl3 旧值 → sd3"""
    assert normalize_architecture_family("sdxl3") == "sd3"


def test_normalize_unknown_to_other():
    """完全未知的值 → other"""
    assert normalize_architecture_family("SomeWeirdModel_v99") == "other"
    assert normalize_architecture_family("") is None
    assert normalize_architecture_family(None) is None


def test_normalize_already_valid():
    """已是标准值则原样返回"""
    assert normalize_architecture_family("sdxl") == "sdxl"
    assert normalize_architecture_family("pony") == "pony"
    assert normalize_architecture_family("flux1_dev") == "flux1_dev"
    assert normalize_architecture_family("anima") == "anima"
    assert normalize_architecture_family("other") == "other"


# ─── 5a-5: extra="forbid" — checkpoint 塞 LoRA 字段被拒 ──────────────

def test_checkpoint_with_lora_fields_rejected():
    """给 checkpoint 塞 primary_trigger 必须被校验拒绝"""
    from pydantic import ValidationError

    bad = {
        "schema_version": "v1.1",
        "asset_type": "checkpoint",
        "filename": "test.safetensors",
        "primary_trigger": "should_not_be_here",
    }

    try:
        validate_asset_card(bad)
        assert False, "应该抛出 ValidationError，但通过了"
    except ValidationError as e:
        errors_str = str(e)
        assert "primary_trigger" in errors_str or "Extra inputs are not permitted" in errors_str


def test_lora_without_primary_trigger_when_explicit_rejected():
    """trigger_mode=explicit 时 primary_trigger 必填"""
    from pydantic import ValidationError

    bad = {
        "schema_version": "v1.1",
        "asset_type": "lora",
        "filename": "test.safetensors",
        "trigger_mode": "explicit",
        "primary_trigger": None,
        "alternative_triggers": [],
    }

    try:
        validate_asset_card(bad)
        assert False, "应该抛出 ValidationError，但通过了"
    except ValidationError:
        pass  # 预期行为


# ─── 5a-6: 正常卡片校验通过 ─────────────────────────────────────────

def test_valid_lora_card_passes():
    valid = {
        "schema_version": "v1.1",
        "asset_type": "lora",
        "filename": "test.safetensors",
        "trigger_mode": "none",
        "primary_trigger": None,
        "alternative_triggers": [],
    }

    card = validate_asset_card(valid)
    assert isinstance(card, LoraCard)
    assert card.trigger_mode.value == "none"


def test_valid_checkpoint_card_passes():
    valid = {
        "schema_version": "v1.1",
        "asset_type": "checkpoint",
        "filename": "test.safetensors",
    }

    card = validate_asset_card(valid)
    assert isinstance(card, CheckpointCard)
