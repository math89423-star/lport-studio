"""
AssetCard — 资产卡片的单一权威 Pydantic schema

所有资产元数据的读写均受此 schema 约束。
schema_version: v1.1

Usage:
    from src.domain.assets.asset_card import validate_asset_card, migrate_card

    # 写入时校验
    card = validate_asset_card(input_dict)

    # 读出时迁移
    data = migrate_card(old_json_from_db)
"""

from __future__ import annotations

from enum import Enum
from typing import Annotated, Any, Dict, List, Literal, Optional, Union

from pydantic import BaseModel, ConfigDict, Field, TypeAdapter, model_validator


# ─── Enums ───────────────────────────────────────────────────────

class AssetType(str, Enum):
    checkpoint = "checkpoint"
    lora = "lora"
    vae = "vae"
    embedding = "embedding"
    controlnet = "controlnet"
    upscaler = "upscaler"
    diffusion_model = "diffusion_model"
    custom_node = "custom_node"


class ArchitectureFamily(str, Enum):
    # ── Stable Diffusion 基础系 ──
    sd15 = "sd15"
    sd2 = "sd2"
    sdxl = "sdxl"
    sd3 = "sd3"
    sd35 = "sd35"
    stable_cascade = "stable_cascade"

    # ── SDXL 派生 / 二次元生态 ──
    pony = "pony"
    illustrious = "illustrious"
    noobai = "noobai"
    animagine = "animagine"

    # ── Flux.1 系 ──
    flux1_dev = "flux1_dev"
    flux1_schnell = "flux1_schnell"
    flux1_pro = "flux1_pro"
    flux1_krea = "flux1_krea"
    flux1_kontext = "flux1_kontext"
    flux1_fill = "flux1_fill"
    flux1_redux = "flux1_redux"
    flux1_canny_depth = "flux1_canny_depth"

    # ── Flux.2 系 ──
    flux2_dev = "flux2_dev"
    flux2_pro = "flux2_pro"
    flux2_max = "flux2_max"
    flux2_flex = "flux2_flex"
    flux2_klein_9b = "flux2_klein_9b"
    flux2_klein_4b = "flux2_klein_4b"

    # ── Anima / 新二次元模型 ──
    anima = "anima"

    # ── 新一代图像模型 ──
    qwen_image = "qwen_image"
    hidream = "hidream"
    hunyuan_image = "hunyuan_image"
    kolors = "kolors"
    pixart = "pixart"
    playground = "playground"

    # ── 兜底 ──
    other = "other"


# ─── ArchitectureFamily 旧值兼容映射 ──────────────────────────────
# sdxl3 不是标准命名，不再作为推荐分类；如 DB 有存量，迁移到 sd3。

_LEGACY_FAMILY_ALIAS: dict[str, str] = {
    "sdxl3": "sd3",          # 旧值 → 最近似标准值
    # Flux 旧值 → 新细化值
    "flux": "flux1_dev",
    "flux_kontext": "flux1_kontext",
    "flux_krea": "flux1_krea",
    "flux_klein": "flux2_klein_9b",
}


# ─── ArchitectureFamily 语义归一化表 ──────────────────────────────
# 将 Civitai / 用户输入的 base_model 字符串映射为 ArchitectureFamily 枚举值。
# key 为小写规范化后的输入，value 为目标枚举值。

_NORMALIZE_FAMILY_MAP: dict[str, str] = {
    # SD 1.5 系
    "sd 1.5": "sd15", "sd1.5": "sd15", "sd 1.5 lcm": "sd15",
    "sd 1.5 hyper": "sd15", "sd 1.5 turbo": "sd15",
    # SD 2.x 系
    "sd 2.0": "sd2", "sd 2.1": "sd2", "sd 2.1 unclip": "sd2",
    "sd2.0": "sd2", "sd2.1": "sd2",
    # SDXL 系（含变体）
    "sdxl 1.0": "sdxl", "sdxl": "sdxl", "sdxl lightning": "sdxl",
    "sdxl hyper": "sdxl", "sdxl distilled": "sdxl", "sdxl turbo": "sdxl",
    "sdxl 1.0 lightning": "sdxl", "sdxl 1.0 hyper": "sdxl",
    # SD3 系
    "sd3": "sd3", "sd 3": "sd3", "sd3 medium": "sd3", "sd3 large": "sd3",
    # SD3.5 系
    "sd3.5": "sd35", "sd 3.5": "sd35", "sd3.5 medium": "sd35",
    "sd3.5 large": "sd35", "sd3.5 large turbo": "sd35",
    # Stable Cascade
    "stable cascade": "stable_cascade",
    # Pony 系
    "pony": "pony", "pony v6": "pony", "pony v7": "pony",
    "pony diffusion": "pony", "pony diffusion v6": "pony",
    # Illustrious 系
    "illustrious": "illustrious", "illustrious xl": "illustrious",
    "illustrious xl v1.0": "illustrious",
    # NoobAI 系
    "noobai": "noobai", "noob ai": "noobai",
    "noobai v-pred": "noobai", "noobai epsilon": "noobai",
    # Animagine 系
    "animagine": "animagine", "animagine xl": "animagine",
    "animagine xl v3": "animagine", "animagine xl v3.1": "animagine",
    "animagine xl v4": "animagine",
    # Flux.1 common
    "flux": "flux1_dev", "flux.1": "flux1_dev", "flux1": "flux1_dev",
    "f.1": "flux1_dev", "flux+": "flux1_dev",

    # Flux.1 Dev
    "flux.1 d": "flux1_dev", "flux.1 dev": "flux1_dev", "flux1 dev": "flux1_dev",

    # Flux.1 Schnell
    "flux.1 s": "flux1_schnell", "flux.1 schnell": "flux1_schnell",
    "flux1 schnell": "flux1_schnell",

    # Flux.1 Pro
    "flux.1 pro": "flux1_pro", "flux1.1 pro": "flux1_pro",

    # Flux.1 Krea
    "flux.1 krea": "flux1_krea", "flux.1 krea dev": "flux1_krea",
    "flux krea": "flux1_krea",

    # Flux.1 Kontext
    "flux.1 kontext": "flux1_kontext", "flux.1 kontext dev": "flux1_kontext",
    "flux kontext": "flux1_kontext",

    # Flux.1 Fill
    "flux.1 fill": "flux1_fill", "flux.1 fill dev": "flux1_fill",
    "flux fill": "flux1_fill",

    # Flux.1 Redux
    "flux.1 redux": "flux1_redux", "flux redux": "flux1_redux",

    # Flux.1 Canny / Depth (legacy, merged)
    "flux.1 canny": "flux1_canny_depth", "flux canny": "flux1_canny_depth",
    "flux.1 depth": "flux1_canny_depth", "flux depth": "flux1_canny_depth",

    # Flux.2 common
    "flux.2": "flux2_dev", "flux2": "flux2_dev",

    # Flux.2 Dev
    "flux.2 d": "flux2_dev", "flux.2 dev": "flux2_dev",

    # Flux.2 Max
    "flux.2 max": "flux2_max",

    # Flux.2 Pro
    "flux.2 pro": "flux2_pro",

    # Flux.2 Flex
    "flux.2 flex": "flux2_flex",

    # Flux.2 Klein
    "flux.2 klein": "flux2_klein_9b",
    "flux.2 klein 9b": "flux2_klein_9b", "flux.2 klein 9b-base": "flux2_klein_9b",
    "flux.2 klein 4b": "flux2_klein_4b",
    "flux klein 4b": "flux2_klein_4b", "flux klein 9b": "flux2_klein_9b",

    # Flux quantized variants (normalize to base, quantization in base_model field)
    "flux.1 dev fp8": "flux1_dev", "flux.1 dev gguf": "flux1_dev",
    "flux.1 dev fp16": "flux1_dev", "flux.1 dev int8": "flux1_dev",
    "flux.1 dev nf4": "flux1_dev",
    "flux.1 schnell fp8": "flux1_schnell", "flux.1 schnell gguf": "flux1_schnell",
    "flux.2 dev fp8": "flux2_dev", "flux.2 dev gguf": "flux2_dev",
    "flux.2 dev fp16": "flux2_dev", "flux.2 dev int8": "flux2_dev",
    "flux.2 dev nf4": "flux2_dev",
    "flux.2 klein 9b fp8": "flux2_klein_9b", "flux.2 klein 9b gguf": "flux2_klein_9b",
    "flux.2 klein 9b fp16": "flux2_klein_9b", "flux.2 klein 9b int8": "flux2_klein_9b",
    "flux.2 klein 9b nf4": "flux2_klein_9b",
    "flux.2 klein 4b fp8": "flux2_klein_4b", "flux.2 klein 4b gguf": "flux2_klein_4b",
    "flux.2 klein 4b fp16": "flux2_klein_4b", "flux.2 klein 4b int8": "flux2_klein_4b",
    "flux.2 klein 4b nf4": "flux2_klein_4b",
    "flux.2 pro fp8": "flux2_pro", "flux.2 pro gguf": "flux2_pro",
    "flux.2 max fp8": "flux2_max", "flux.2 max gguf": "flux2_max",
    # Flux Dev / Schnell (不带版本号 → Flux.1)
    "flux dev": "flux1_dev", "flux schnell": "flux1_schnell",
    "flux pro": "flux1_pro",
    # Anima
    "anima": "anima",
    # Qwen Image
    "qwen image": "qwen_image", "qwen image 2.7": "qwen_image",
    "qwen image 7b": "qwen_image",
    # HiDream
    "hidream": "hidream", "hi dream": "hidream",
    # Hunyuan Image
    "hunyuan": "hunyuan_image", "hunyuan 1": "hunyuan_image",
    "hunyuan image": "hunyuan_image", "hunyuan dit": "hunyuan_image",
    # Kolors
    "kolors": "kolors",
    # PixArt
    "pixart": "pixart", "pixart a": "pixart", "pixart alpha": "pixart",
    "pixart sigma": "pixart", "pixart delta": "pixart",
    # Playground
    "playground": "playground", "playground v2": "playground",
    "playground v2.5": "playground",
}


def normalize_architecture_family(raw: str | None) -> str | None:
    """将原始 base_model 字符串归一化为 ArchitectureFamily 枚举值。

    调用时机：
      - 用户手动编辑资产元数据并保存时（API write path）
      - Civitai 等外部数据导入时
      - 旧数据读取时作为兜底迁移

    归一化策略（按优先级）：
      1. None / 空字符串 → None
      2. 旧值别名映射（LEGACY_FAMILY_ALIAS）
      3. 直接枚举成员匹配（已为标准值）
      4. 大小写不敏感枚举匹配
      5. 语义归一化表（NORMALIZE_FAMILY_MAP）匹配
      6. 以上均不匹配 → "other"

    Returns:
        标准化的 ArchitectureFamily 枚举值字符串，或 None（输入为空时）。
    """
    if not raw or not raw.strip():
        return None

    cleaned = raw.strip()

    # Step 1: 旧值别名（如 sdxl3 → sd3）
    lower = cleaned.lower()
    if lower in _LEGACY_FAMILY_ALIAS:
        return _LEGACY_FAMILY_ALIAS[lower]

    # Step 2: 直接枚举匹配（精确 match）
    try:
        ArchitectureFamily(cleaned)
        return cleaned
    except ValueError:
        pass

    # Step 3: 大小写不敏感枚举匹配
    try:
        normalized_enum = ArchitectureFamily(lower)
        return normalized_enum.value
    except ValueError:
        pass

    # Step 4: 语义归一化表
    # 尝试完整匹配
    if lower in _NORMALIZE_FAMILY_MAP:
        return _NORMALIZE_FAMILY_MAP[lower]

    # 尝试去除版本号和尾缀后匹配
    import re
    stripped = re.sub(r'\s*(v?\d[\d.]*|xl|lightning|hyper|turbo|distilled|medium|large|lcm)\s*$', '', lower, flags=re.IGNORECASE).strip()
    if stripped != lower and stripped in _NORMALIZE_FAMILY_MAP:
        return _NORMALIZE_FAMILY_MAP[stripped]

    # Step 5: 兜底
    return "other"


class SemanticRole(str, Enum):
    character = "character"
    style = "style"
    outfit = "outfit"
    pose = "pose"
    concept = "concept"
    detail = "detail"
    quality = "quality"
    effect = "effect"
    fix = "fix"
    background = "background"
    expression = "expression"
    lighting = "lighting"
    object = "object"
    body = "body"
    hair = "hair"


class TriggerMode(str, Enum):
    explicit = "explicit"       # 有明确触发词
    none = "none"              # 无触发词（靠概念词或 prompt 上下文激活）
    concept_only = "concept_only"  # 靠概念词激活


class TriggerPlacement(str, Enum):
    text_g = "text_g"
    text_l = "text_l"
    both = "both"


# ─── Base —────────────────────────────────────────────────────────

class AssetCardBase(BaseModel):
    """所有资产类型的公共字段"""

    model_config = ConfigDict(extra="forbid")

    schema_version: str = Field(default="v1.1", frozen=True)
    asset_type: AssetType

    # 标识
    filename: str = Field(..., description="唯一标识，不含路径")
    display_name: str = Field(default="", description="展示名")
    file_path: Optional[str] = Field(default=None, description="相对于 models 目录的路径")

    # 架构
    architecture_family: Optional[ArchitectureFamily] = Field(default=None)
    compatible_with: List[ArchitectureFamily] = Field(default_factory=list)

    # 用户内容
    user_notes: str = Field(default="")
    thumbnail_path: Optional[str] = Field(default=None, description="缩略图路径（入库）")

    # 状态
    is_enabled: bool = Field(default=True)

    # 统计（由系统更新，非用户填写）
    usage_count: int = Field(default=0)
    last_used_at: Optional[str] = Field(default=None)


# ─── Checkpoint —──────────────────────────────────────────────────

class CheckpointCard(AssetCardBase):
    """Checkpoint 大模型专属字段"""

    asset_type: Literal[AssetType.checkpoint] = AssetType.checkpoint

    base_model: Optional[str] = Field(default=None, description="基础模型名")
    recommended_sampler: Optional[str] = Field(default=None)
    recommended_scheduler: Optional[str] = Field(default=None)
    recommended_steps: Optional[int] = Field(default=None, ge=1, le=200)
    recommended_cfg: Optional[float] = Field(default=None, ge=1.0, le=30.0)


# ─── Diffusion Model —───────────────────────────────────────────────

class DiffusionModelCard(AssetCardBase):
    """Diffusion Model (UNet) 专属字段 — 与 Checkpoint 一致"""

    asset_type: Literal[AssetType.diffusion_model] = AssetType.diffusion_model

    base_model: Optional[str] = Field(default=None, description="基础模型名")
    recommended_sampler: Optional[str] = Field(default=None)
    recommended_scheduler: Optional[str] = Field(default=None)
    recommended_steps: Optional[int] = Field(default=None, ge=1, le=200)
    recommended_cfg: Optional[float] = Field(default=None, ge=1.0, le=30.0)


# ─── LoRA —────────────────────────────────────────────────────────

class LoraCard(AssetCardBase):
    """LoRA 专属字段 —— sdxl_translator input1 的数据契约"""

    asset_type: Literal[AssetType.lora] = AssetType.lora

    semantic_role: Optional[SemanticRole] = Field(default=None)

    # ── 触发词（统一命名，取代旧 triggers.primary / triggers.secondary / trigger_words 等）──
    trigger_mode: TriggerMode = Field(default=TriggerMode.none)
    primary_trigger: Optional[str] = Field(default=None)
    alternative_triggers: List[str] = Field(default_factory=list)
    concept_tags: List[str] = Field(default_factory=list, description="概念词 / recommended tags")

    trigger_placement: TriggerPlacement = Field(default=TriggerPlacement.both)

    # ── 强度 ──
    strength_default: Optional[float] = Field(default=None, ge=0.0, le=2.0)
    strength_range_min: Optional[float] = Field(default=None, ge=0.0, le=2.0)
    strength_range_max: Optional[float] = Field(default=None, ge=0.0, le=2.0)

    @model_validator(mode="after")
    def validate_trigger_consistency(self) -> "LoraCard":
        if self.trigger_mode == TriggerMode.explicit and not self.primary_trigger:
            raise ValueError("trigger_mode=explicit 时 primary_trigger 必填")
        return self

    def get_all_triggers(self) -> List[str]:
        """返回所有可用触发词（供 downstream 消费）"""
        result: List[str] = []
        if self.trigger_mode == TriggerMode.explicit and self.primary_trigger:
            result.append(self.primary_trigger)
        result.extend(self.alternative_triggers)
        return result


# ─── Other types (lightweight base) ───────────────────────────────

class VAECard(AssetCardBase):
    asset_type: Literal[AssetType.vae] = AssetType.vae
    extra: Dict[str, Any] = Field(default_factory=dict)


class EmbeddingCard(AssetCardBase):
    asset_type: Literal[AssetType.embedding] = AssetType.embedding
    extra: Dict[str, Any] = Field(default_factory=dict)


class ControlNetCard(AssetCardBase):
    asset_type: Literal[AssetType.controlnet] = AssetType.controlnet
    extra: Dict[str, Any] = Field(default_factory=dict)


class UpscalerCard(AssetCardBase):
    asset_type: Literal[AssetType.upscaler] = AssetType.upscaler
    extra: Dict[str, Any] = Field(default_factory=dict)


class CustomNodeCard(AssetCardBase):
    asset_type: Literal[AssetType.custom_node] = AssetType.custom_node
    extra: Dict[str, Any] = Field(default_factory=dict)


# ─── Discriminated Union —─────────────────────────────────────────

AssetCardType = Union[
    CheckpointCard,
    DiffusionModelCard,
    LoraCard,
    VAECard,
    EmbeddingCard,
    ControlNetCard,
    UpscalerCard,
    CustomNodeCard,
]

_asset_card_adapter = TypeAdapter(
    Annotated[
        AssetCardType,
        Field(discriminator="asset_type"),
    ]
)

AssetCard = AssetCardType  # 类型别名，方便外部使用


def validate_asset_card(data: dict):
    """校验并返回对应的卡片类型实例"""
    return _asset_card_adapter.validate_python(data)


# ─── Migration v1.0 → v1.1 —──────────────────────────────────────

def migrate_card(raw: dict) -> dict:
    """
    将旧 v1.0 metadata_json 升级为 v1.1 合法结构。

    迁移规则：
    - triggers.primary → primary_trigger
    - triggers.secondary / triggers.alternatives → alternative_triggers
    - 推断 trigger_mode：有 primary_trigger → explicit，否则 none
    - 新字段 concept_tags / strength_default 等 → 填默认值
    - 移除 user_rating 键（功能已删除）
    - 升级 schema_version
    - architecture_family → 语义归一化（含旧值别名、大小写、Civitai 映射、未知→other）
    """
    from src.utils.logger import global_logger

    version = raw.get("schema_version", "v1.0")
    if version == "v1.1":
        migrated = dict(raw)  # 浅拷贝，避免修改原始入参
        _sanitize_architecture_family(migrated, global_logger)
        return migrated

    asset_type = raw.get("asset_type", "lora")
    architecture = raw.get("architecture", {}) or {}
    semantic = raw.get("semantic", {}) or {}
    old_triggers = raw.get("triggers", {}) or {}

    # 基础字段
    migrated = {
        "schema_version": "v1.1",
        "asset_type": asset_type,
        "filename": raw.get("filename", ""),
        "display_name": raw.get("display_name", ""),
        "file_path": raw.get("file_path"),
        "architecture_family": architecture.get("family"),
        "compatible_with": architecture.get("compatible_with", []),
        "user_notes": raw.get("user_notes", ""),
        "thumbnail_path": raw.get("thumbnail_path"),
        "is_enabled": raw.get("is_enabled", True),
        "usage_count": raw.get("usage_count", 0),
        "last_used_at": raw.get("last_used_at"),
    }

    # rating 已删除，不迁移

    if asset_type == "checkpoint" or asset_type == "diffusion_model":
        migrated["base_model"] = architecture.get("base_model")
        migrated["recommended_sampler"] = None
        migrated["recommended_scheduler"] = None
        migrated["recommended_steps"] = None
        migrated["recommended_cfg"] = None

    elif asset_type == "lora":
        migrated["semantic_role"] = semantic.get("role")
        primary = old_triggers.get("primary", "")
        alts = old_triggers.get("secondary") or old_triggers.get("alternatives") or old_triggers.get("alternative_triggers") or []
        if isinstance(alts, str):
            alts = [alts]

        migrated["primary_trigger"] = primary if primary else None
        migrated["alternative_triggers"] = alts
        migrated["concept_tags"] = old_triggers.get("concept_tags", [])
        migrated["trigger_mode"] = _infer_trigger_mode(primary, alts, migrated["concept_tags"])
        migrated["trigger_placement"] = old_triggers.get("placement", "both")
        migrated["strength_default"] = raw.get("strength_default")
        migrated["strength_range_min"] = raw.get("strength_range_min")
        migrated["strength_range_max"] = raw.get("strength_range_max")

    else:
        migrated["extra"] = raw.get("extra", {})

    _sanitize_architecture_family(migrated, global_logger)
    return migrated


def _sanitize_architecture_family(migrated: dict, logger) -> None:
    """规范化 architecture_family。

    调用 normalize_architecture_family 做语义归一化，覆盖：
      - case-normalize（SDXL→sdxl）
      - legacy alias（sdxl3→sd3）
      - 语义匹配（Flux.1 Dev→flux）
      - 未知值兜底→other
    """
    af = migrated.get("architecture_family")
    if af is None or af == "":
        migrated["architecture_family"] = None
        return

    normalized = normalize_architecture_family(af)
    if normalized is None:
        migrated["architecture_family"] = None
        return

    if normalized != af:
        logger.warning(
            f"[migrate_card] architecture_family 归一化: '{af}' → '{normalized}'"
        )

    migrated["architecture_family"] = normalized


def _infer_trigger_mode(primary: str | None, alts: list, concept_tags: list) -> str:
    if primary:
        return "explicit"
    if concept_tags:
        return "concept_only"
    return "none"
