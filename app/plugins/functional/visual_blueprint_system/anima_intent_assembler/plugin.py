"""Node 1 — Anima Intent Assembler 插件 (独立目录)
管线位置: external_asset_resolver → anima_intent_assembler → anima_renderer_linter
"""
from __future__ import annotations

from pydantic import BaseModel, Field
from typing import Any, Callable, Dict, List, Optional
import logging
import sys
from pathlib import Path

plugins_path = Path(__file__).parent.parent.parent.parent
if str(plugins_path) not in sys.path:
    sys.path.insert(0, str(plugins_path))

from base import PluginBase, PluginMetadata, PluginParameterConfig

try:
    from app.plugins.functional.common.llm.llm_client import LLMClient, detect_tier
except ImportError:
    from functional.common.llm.llm_client import LLMClient, detect_tier

try:
    from app.plugins.functional.common.http_errors import CloudEngineError, ErrorCode
except ImportError:
    from functional.common.http_errors import CloudEngineError, ErrorCode

_logger = logging.getLogger(__name__)

_TIER_TO_SKILL = {
    "strong": "LPORT_ANIMA_ASSEMBLY_PLAN_DIRECTOR_DEV_v1.0",
    "lite": "LPORT_ANIMA_ASSEMBLY_PLAN_ENCODER_LITE_v1.0",
}
_SKILL_ROOT = Path(__file__).parent.parent / "anima_family" / "skills"


class AnimaIntentAssemblerInput(BaseModel):
    visual_blueprint: Dict[str, Any] = Field(
        default_factory=dict, description="上游 VisualBlueprintIR",
        json_schema_extra={"portType": "json"},
    )
    resolved_anchors: List[Dict[str, Any]] = Field(
        default_factory=list, description="Node R 解析的资产锚点",
        json_schema_extra={"portType": "json"},
    )
    llm_config_id: str = Field(
        default="", description="LLM 配置 ID",
        json_schema_extra={"portType": "enum", "options": []},
    )
    skill_tier: str = Field(
        default="auto",
        description="LLM Skill 选择",
        json_schema_extra={
            "portType": "enum",
            "options": [
                {"label": "自动检测", "value": "auto"},
                {"label": "Director Dev（云端强模型）", "value": "strong"},
                {"label": "Encoder Lite — 8B（本地轻量）", "value": "lite"},
            ],
        },
    )


class AnimaIntentAssemblerOutput(BaseModel):
    visual_blueprint: Dict[str, Any] = Field(
        default_factory=dict, description="透传的 VisualBlueprintIR",
        json_schema_extra={"portType": "json"},
    )
    assembly_plan: Dict[str, Any] = Field(
        default_factory=dict, description="AnimaAssemblyPlan",
        json_schema_extra={"portType": "json"},
    )
    fidelity_pins: List[Dict[str, Any]] = Field(
        default_factory=list, description="C2 保真度引脚",
        json_schema_extra={"portType": "json", "defaultPinned": False},
    )


class AnimaIntentAssemblerPlugin(PluginBase):
    """Anima 意图组装器 (Node 1) — VisualBlueprintIR → AnimaAssemblyPlan"""

    def __init__(self):
        super().__init__()
        self.llm_client = LLMClient()

    @property
    def metadata(self) -> PluginMetadata:
        return PluginMetadata(
            name="anima_intent_assembler",
            display_name="意图组装（ANIMA）",
            version="0.2.0",
            author="L-Port Team",
            description="将视觉蓝图 IR 与资产锚点组装为可渲染的组装计划。",
            tags=["Anima", "Assembler", "VB"],
            category="plugin", role="process",
        )

    def get_input_schema(self) -> type[BaseModel]:
        llm_field = AnimaIntentAssemblerInput.model_fields["llm_config_id"]
        if llm_field.json_schema_extra:
            llm_field.json_schema_extra["options"] = self.llm_client.get_llm_config_options()
        llm_field.default = self.llm_client.get_default_llm_config_id()
        return AnimaIntentAssemblerInput

    def get_output_schema(self) -> type[BaseModel]:
        return AnimaIntentAssemblerOutput

    def get_parameter_config(self) -> Dict[str, PluginParameterConfig]:
        return {
            "visual_blueprint": PluginParameterConfig(pinnable=True, importance=10, default_pinned=True),
            "resolved_anchors": PluginParameterConfig(pinnable=True, importance=9, default_pinned=True),
            "llm_config_id": PluginParameterConfig(pinnable=True, importance=9, default_pinned=False),
            "skill_tier": PluginParameterConfig(pinnable=True, importance=4, default_pinned=False, advanced=True),
        }

    async def execute(self, inputs: Dict[str, Any], context: Dict[str, Any]) -> Dict[str, Any]:
        visual_blueprint = inputs.get("visual_blueprint") or {}
        resolved_anchors = inputs.get("resolved_anchors") or []
        llm_config_id = inputs.get("llm_config_id", "")
        skill_tier_override = inputs.get("skill_tier", "auto")

        from functional.visual_blueprint_system.anima_family.nodes import validate_ir_readiness, assemble_plan
        from functional.visual_blueprint_system.anima_family.fidelity import build_fidelity_pins

        case_id = context.get("session_id", "unknown")[:32]

        # Node 0: IR Readiness
        try:
            readiness = validate_ir_readiness(visual_blueprint, case_id=case_id)
            if readiness.status == "FAIL":
                _logger.warning("[Node 1] IR readiness FAIL")
                return {"visual_blueprint": visual_blueprint, "assembly_plan": {"error": "ir_readiness_fail", "detail": readiness.to_dict()}, "fidelity_pins": []}
        except Exception as e:
            _logger.warning("[Node 1] IR validation error: %s", e)

        # C2: Build fidelity pins
        fidelity_pins_serialized: List[Dict[str, Any]] = []
        if resolved_anchors:
            try:
                from functional.visual_blueprint_system.anima_family.anima_pipeline import _deserialize_resolved_anchors
                anchor_objects = _deserialize_resolved_anchors(resolved_anchors)
                pins, _trace = build_fidelity_pins(anchor_objects)
                fidelity_pins_serialized = [p.to_dict() for p in pins]
            except Exception as e:
                _logger.warning("[Node 1] Fidelity pin build failed: %s", e)

        # Resolve LLM
        tier = skill_tier_override
        llm_call: Optional[Callable] = None
        if tier == "auto":
            try:
                llm_config = self.llm_client.get_llm_config_from_db(llm_config_id) if llm_config_id else self.llm_client.get_active_llm_config()
                detected_tier = detect_tier(llm_config)
                skill_filename = _TIER_TO_SKILL.get(detected_tier)
                if skill_filename:
                    llm_call = self._build_llm_call(skill_filename, llm_config)
                    tier = detected_tier
            except Exception as e:
                _logger.warning("[Node 1] LLM auto-detect failed: %s", e)
        elif tier in _TIER_TO_SKILL:
            skill_filename = _TIER_TO_SKILL[tier]
            try:
                llm_config = self.llm_client.get_llm_config_from_db(llm_config_id) if llm_config_id else None
                llm_call = self._build_llm_call(skill_filename, llm_config)
            except Exception as e:
                _logger.warning("[Node 1] LLM setup failed: %s", e)

        # Assemble
        _logger.info("[Node 1] Assembling (tier=%s, llm=%s)...", tier, "yes" if llm_call else "deterministic")
        node1_config = {}
        if tier in _TIER_TO_SKILL:
            node1_config["skill_name"] = _TIER_TO_SKILL[tier]
        try:
            assembly_plan = await assemble_plan(
                visual_blueprint, case_id=case_id, llm_call=llm_call,
                config=node1_config if node1_config else None,
                resolved_anchors=resolved_anchors, fidelity_pins=fidelity_pins_serialized,
            )
        except Exception as e:
            _logger.exception("[Node 1] Assembly failed: %s", e)
            is_moderation = (
                CloudEngineError is not None
                and isinstance(e, CloudEngineError)
                and e.code == ErrorCode.CONTENT_MODERATION
            )
            if is_moderation:
                error_detail = (
                    f"[外部审核拒绝] 云端模型拒绝了此内容（归因: external_content_moderation）。"
                    f"建议: 将 skill_tier 切换为 'lite' 使用本地 8B 无审查模型重试。"
                    f"详情: {e}"
                )
            else:
                error_detail = str(e)
            return {"visual_blueprint": visual_blueprint, "assembly_plan": {"error": "assembly_failed", "detail": error_detail}, "fidelity_pins": fidelity_pins_serialized}

        return {"visual_blueprint": visual_blueprint, "assembly_plan": assembly_plan.to_dict(), "fidelity_pins": fidelity_pins_serialized}

    def _build_llm_call(self, skill_filename: str, llm_config: Optional[Dict[str, Any]]) -> Optional[Callable]:
        from functional.visual_blueprint_system.anima_family.core.skill_loader import SkillLoader as AnimaSkillLoader

        skill_path = _SKILL_ROOT / f"{skill_filename}.md"
        if not skill_path.exists():
            _logger.warning("[Node 1] Skill not found: %s", skill_path)
            return None

        loader = AnimaSkillLoader(_SKILL_ROOT)
        skill_content = loader.load_skill(skill_filename)
        if not skill_content:
            return None

        async def _call_llm(system_prompt: str, user_prompt: str) -> str:
            raw_response, _, _ = await self.llm_client.call_api(
                llm_config=llm_config, system_prompt=system_prompt,
                user_prompt=user_prompt, requested_max_tokens=16384,
            )
            return raw_response

        return _call_llm
