"""Node R — External Asset Resolver 插件 (独立目录)
管线位置: blueprint_critic → external_asset_resolver → anima_intent_assembler
"""
from __future__ import annotations

from pydantic import BaseModel, Field
from typing import Any, Dict, List
import logging
import sys
from pathlib import Path

plugins_path = Path(__file__).parent.parent.parent.parent
if str(plugins_path) not in sys.path:
    sys.path.insert(0, str(plugins_path))

from base import PluginBase, PluginMetadata, PluginParameterConfig

_logger = logging.getLogger(__name__)


class ExternalAssetResolverInput(BaseModel):
    visual_blueprint: Dict[str, Any] = Field(
        default_factory=dict,
        description="上游 VisualBlueprintIR (来自 blueprint_critic)",
        json_schema_extra={"portType": "json"},
    )


class ExternalAssetResolverOutput(BaseModel):
    visual_blueprint: Dict[str, Any] = Field(
        default_factory=dict, description="透传的 VisualBlueprintIR",
        json_schema_extra={"portType": "json"},
    )
    resolved_anchors: List[Dict[str, Any]] = Field(
        default_factory=list, description="解析后的资产锚点",
        json_schema_extra={"portType": "json"},
    )
    series_tags: List[str] = Field(
        default_factory=list, description="解析出的系列标签",
        json_schema_extra={"portType": "json", "defaultPinned": False},
    )
    unresolved_mentions: List[str] = Field(
        default_factory=list, description="未能解析的角色提及",
        json_schema_extra={"portType": "json", "defaultPinned": False},
    )
    diagnostics: Dict[str, Any] = Field(
        default_factory=dict, description="解析器诊断信息",
        json_schema_extra={"portType": "json", "defaultPinned": False},
    )
    # C6.2D: C4 Resolution UI states for frontend readonly display
    resolution_ui_states: List[Dict[str, Any]] = Field(
        default_factory=list, description="C4 角色解析 UI 状态 (只读，不执行暂停/确认)",
        json_schema_extra={"portType": "json", "defaultPinned": False},
    )


class ExternalAssetResolverPlugin(PluginBase):
    """Anima 外部资产解析器 (Node R) — 从 IR 提取角色/画师提及，调用 Resolver 获取 canonical token。"""

    @property
    def metadata(self) -> PluginMetadata:
        return PluginMetadata(
            name="external_asset_resolver",
            display_name="角色与IP翻译（ANIMA）",
            version="0.1.0",
            author="L-Port Team",
            description="将 IR 中的角色/画师模糊提及解析为标准 token，产出资产锚点。",
            tags=["Anima", "Asset", "Resolver", "VB"],
            category="plugin", role="process",
        )

    def get_input_schema(self) -> type[BaseModel]:
        return ExternalAssetResolverInput

    def get_output_schema(self) -> type[BaseModel]:
        return ExternalAssetResolverOutput

    def get_parameter_config(self) -> Dict[str, PluginParameterConfig]:
        return {"visual_blueprint": PluginParameterConfig(pinnable=True, importance=10, default_pinned=True)}

    async def execute(self, inputs: Dict[str, Any], context: Dict[str, Any]) -> Dict[str, Any]:
        visual_blueprint = inputs.get("visual_blueprint") or {}

        # 提取角色提及
        character_mentions: List[str] = []
        # AR-26: Collect text_en_hints from character_anchors for resolver
        text_en_hints: List[str] = []
        for anchor in visual_blueprint.get("character_anchors", []):
            name = anchor.get("name") or anchor.get("raw_mention", "")
            if name:
                character_mentions.append(name)
            # AR-26: text_en_hint is the LLM's English name hint — valuable for resolver
            en_hint = anchor.get("text_en_hint", "") or ""
            if en_hint and en_hint not in text_en_hints:
                text_en_hints.append(en_hint)
        for kc in visual_blueprint.get("key_concepts", []):
            if kc.get("dimension") == "character" and kc.get("source") == "user_stated":
                text = kc.get("text_cn") or kc.get("text_en", "")
                if text and text not in character_mentions:
                    character_mentions.append(text)

        franchise_hints = visual_blueprint.get("franchise_hints", [])
        franchise_sources = visual_blueprint.get("franchise_sources", [])
        for a in visual_blueprint.get("character_anchors", []):
            if a.get("series") and a["series"] not in franchise_hints:
                franchise_hints.append(a["series"])
                # AR-28: Carry through franchise_source from character_anchor
                fs = a.get("franchise_source", "")
                if fs:
                    franchise_sources.append(fs)
                else:
                    franchise_sources.append("")

        resolved_anchors: List[Dict[str, Any]] = []
        series_tags: List[str] = []
        unresolved: List[str] = []
        diagnostics: Dict[str, Any] = {}

        if not character_mentions:
            _logger.info("[Node R] No character mentions — skipping")
            return {
                "visual_blueprint": visual_blueprint,
                "resolved_anchors": resolved_anchors,
                "series_tags": series_tags,
                "unresolved_mentions": unresolved,
                "diagnostics": {"status": "skipped_no_mentions"},
                "resolution_ui_states": [],
            }

        try:
            from functional.visual_blueprint_system.anima_family.external_asset_resolver.resolver import Resolver
            from functional.visual_blueprint_system.anima_family.external_asset_resolver.schemas import ResolverInput
            from functional.visual_blueprint_system.anima_family.external_asset_resolver.resolver_config import ResolverConfig
            from functional.visual_blueprint_system.anima_family.external_asset_resolver.provider_factory import (
                build_real_providers,
                generate_provider_manifest,
            )

            # C6.1A: Build real providers (site_tags snapshot + Live Danbooru + gchar + EmptyProvider)
            _providers = build_real_providers(
                enable_live_danbooru=True,
                live_danbooru_mode="hybrid",
                enable_gchar=True,
            )
            _config = ResolverConfig(providers=_providers)
            resolver = Resolver(_config)

            # Generate provider manifest on first run (side-effect: healthchecks all providers)
            _manifest = generate_provider_manifest(_providers)
            _logger.info(
                "[Node R] Providers wired: attempted=%s, called will be determined at resolve time",
                [p.id for p in _providers],
            )
            _logger.info(
                "[Node R] Provider health: %s",
                {e.provider_id: e.health_status for e in _manifest.entries},
            )
            diagnostics["provider_manifest"] = _manifest.to_dict()

            # C6.1C: Extract NameCandidates from IR text_en
            from functional.visual_blueprint_system.anima_family.external_asset_resolver.name_candidate import (
                extract_name_candidates,
            )
            _name_candidates = extract_name_candidates(visual_blueprint)
            _name_candidates_dicts = [nc.to_dict() for nc in _name_candidates]

            # AR-26: Supplement with text_en_hints from character_anchors
            for hint in text_en_hints:
                # Check if already covered by extracted name_candidates
                already_covered = any(
                    nc.get("normalized_value", "").lower() == hint.lower()
                    for nc in _name_candidates_dicts
                )
                if not already_covered:
                    _name_candidates_dicts.append({
                        "value": hint,
                        "normalized_value": hint.lower().replace(" ", "_"),
                        "source": "ir_text_en",
                        "series_candidate": "",
                        "raw_value": hint,
                    })

            _logger.info(
                "[Node R] Extracted %d name candidates from IR text_en + %d from character_anchors: %s",
                len(_name_candidates),
                len(text_en_hints),
                [(nc.get("value"), nc.get("series_candidate", "")) for nc in _name_candidates_dicts],
            )

            resolver_input = ResolverInput(
                case_id=context.get("session_id", "unknown")[:32],
                source_ir_id=visual_blueprint.get("meta", {}).get("version", "unknown"),
                character_mentions=character_mentions,
                franchise_hints=franchise_hints,
                franchise_sources=franchise_sources,
                creative_context=visual_blueprint.get("creative_context", {}),
                name_candidates=_name_candidates_dicts,
            )

            import asyncio
            resolver_output = await asyncio.to_thread(resolver.resolve, resolver_input)
            resolved_anchors = [a.to_dict() for a in resolver_output.resolved_anchors]
            series_tags = resolver_output.series_tags
            unresolved = resolver_output.unresolved_mentions
            diagnostics = resolver_output.diagnostics
            _logger.info("[Node R] %d resolved, %d unresolved", len(resolved_anchors), len(unresolved))

            # C6.2D: Build C4 Resolution UI states for frontend readonly display
            from functional.visual_blueprint_system.anima_family.resolution_interaction.ui_state_builder import (
                build_all_ui_states,
            )
            _ui_states = build_all_ui_states(resolver_output)
            resolution_ui_states = [us.to_dict() for us in _ui_states]
            _logger.info(
                "[Node R] C4 UI states built: %d anchors, statuses=%s",
                len(resolution_ui_states),
                [(us.anchor_id, us.display_status) for us in _ui_states],
            )
        except Exception as e:
            _logger.warning("[Node R] Resolution failed (non-fatal): %s", e)
            diagnostics = {"error": str(e), "status": "resolver_error"}
            resolution_ui_states = []

        return {
            "visual_blueprint": visual_blueprint,
            "resolved_anchors": resolved_anchors,
            "series_tags": series_tags,
            "unresolved_mentions": unresolved,
            "diagnostics": diagnostics,
            "resolution_ui_states": resolution_ui_states,
        }
