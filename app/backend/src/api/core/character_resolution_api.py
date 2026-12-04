"""C4 — Character Resolution API

把 Node R / C2 / C3 的解析状态暴露给前端角色选择器和 Copilot。

Blueprint ref: docs/C4_ROBUSTNESS_TYPO_FRONTEND_CONFIRMATION_BLUEPRINT.md §C4.5

Endpoints:
  POST /api/anima/character-resolution/preview
  POST /api/anima/character-resolution/decision
  GET  /api/anima/runs/<run_id>/character-resolution-diagnostics
"""

import json
import os
import sys
from datetime import datetime, timezone
from flask import Blueprint, jsonify, request, current_app

character_resolution_bp = Blueprint('character_resolution', __name__)

# 确保 anima_family 在 path 中
_ANIMA_PATH = os.path.join(
    os.path.dirname(__file__), '..', '..', '..', '..',
    'plugins', 'functional', 'visual_blueprint_system'
)
if _ANIMA_PATH not in sys.path:
    sys.path.insert(0, _ANIMA_PATH)


def _get_c4_module():
    """延迟导入 C4 模块，避免启动时加载失败阻塞整个 app。"""
    from anima_family.resolution_interaction import (
        build_resolution_ui_state,
        build_all_ui_states,
        validate_user_decision,
        generate_batch_diagnostics,
        CharacterResolutionUIState,
        UserResolutionDecision,
        BatchResolutionDiagnostics,
    )
    return {
        "build_resolution_ui_state": build_resolution_ui_state,
        "build_all_ui_states": build_all_ui_states,
        "validate_user_decision": validate_user_decision,
        "generate_batch_diagnostics": generate_batch_diagnostics,
        "CharacterResolutionUIState": CharacterResolutionUIState,
        "UserResolutionDecision": UserResolutionDecision,
        "BatchResolutionDiagnostics": BatchResolutionDiagnostics,
    }


# ══════════════════════════════════════════════════════════════════════════════
# POST /api/anima/character-resolution/preview
# ══════════════════════════════════════════════════════════════════════════════

@character_resolution_bp.route('/anima/character-resolution/preview', methods=['POST'])
def character_resolution_preview():
    """解析用户输入文本中的角色提及，返回 UI 状态列表。

    输入:
      {
        "text": "画一个崩坏星穹铁道的达黑塔，穿女仆装",
        "locale": "zh-CN",
        "mode": "interactive"
      }

    输出:
      {
        "ui_states": [CharacterResolutionUIState, ...],
        "batch_diagnostics": BatchResolutionDiagnostics | null,
        "provider_diagnostics": {},
        "release_boundary": {
          "external_providers_used": [...],
          "not_lport_owned_data": true
        }
      }

    注意: 此端点不触发实际渲染，只返回解析状态。交互模式下 ambiguous 会返回所有候选而不自动选择。
    """
    try:
        data = request.get_json(silent=True) or {}
        text = (data.get("text") or "").strip()
        mode = (data.get("mode") or "interactive").strip()

        if not text:
            return jsonify({"error": "text is required"}), 400

        # ── 运行 Node R resolver ──
        try:
            from anima_family.external_asset_resolver import (
                Resolver,
                ResolverConfig,
                ResolverInput,
            )
            from anima_family.external_asset_resolver.providers import (
                SiteTagsSnapshotProvider,
                GcharProvider,
                CharacterIndexProvider,
                EmptyProvider,
            )

            # 构建 resolver（使用可用 providers）
            providers = []
            try:
                providers.append(SiteTagsSnapshotProvider())
            except Exception:
                pass
            try:
                providers.append(GcharProvider())
            except Exception:
                pass
            try:
                providers.append(CharacterIndexProvider())
            except Exception:
                pass

            if not providers:
                # EmptyProvider fallback: 所有角色都是 unresolved
                providers.append(EmptyProvider())

            config = ResolverConfig(providers=providers)
            resolver = Resolver(config=config)

            resolver_input = ResolverInput(
                case_id=f"preview_{datetime.now(timezone.utc).timestamp()}",
                source_ir_id="",
                character_mentions=[text],
                franchise_hints=[],
                creative_context={},
            )

            resolver_output = resolver.resolve(resolver_input)

        except Exception as resolver_err:
            current_app.logger.warning(f"Resolver unavailable, using empty output: {resolver_err}")
            # EmptyProvider fallback
            from anima_family.external_asset_resolver import ResolverOutput
            resolver_output = ResolverOutput(
                case_id="preview_fallback",
                resolved_anchors=[],
                diagnostics={"resolver_error": str(resolver_err)},
            )

        # ── 构建 UI states ──
        try:
            c4 = _get_c4_module()
        except Exception as import_err:
            return jsonify({
                "error": "C4 module not available",
                "detail": str(import_err),
            }), 500

        ui_states = c4["build_all_ui_states"](resolver_output)

        # ── Batch diagnostics（仅 batch 模式） ──
        batch_diagnostics = None
        if mode == "batch":
            batch_diagnostics = c4["generate_batch_diagnostics"](ui_states)
            batch_diagnostics = batch_diagnostics.to_dict()

        # ── 序列化 UI states ──
        ui_state_dicts = [s.to_dict() for s in ui_states]

        return jsonify({
            "ui_states": ui_state_dicts,
            "batch_diagnostics": batch_diagnostics,
            "provider_diagnostics": resolver_output.diagnostics if hasattr(resolver_output, 'diagnostics') else {},
            "release_boundary": {
                "external_providers_used": ["site_tags_snapshot", "gchar", "character_index"],
                "not_lport_owned_data": True,
            },
        })

    except Exception as exc:
        current_app.logger.exception("Character resolution preview failed")
        return jsonify({"error": str(exc)}), 500


# ══════════════════════════════════════════════════════════════════════════════
# POST /api/anima/character-resolution/decision
# ══════════════════════════════════════════════════════════════════════════════

@character_resolution_bp.route('/anima/character-resolution/decision', methods=['POST'])
def character_resolution_decision():
    """接收用户选择/确认，返回验证结果。

    输入: UserResolutionDecision JSON

    输出:
      {
        "accepted": true/false,
        "requires_reverify": true/false,
        "reason": "...",
        "updated_anchor": {...},
        "diagnostics": {...}
      }
    """
    try:
        data = request.get_json(silent=True) or {}

        # ── 构建 UserResolutionDecision ──
        c4 = _get_c4_module()
        decision = c4["UserResolutionDecision"](
            anchor_id=data.get("anchor_id", ""),
            decision_type=data.get("decision_type", ""),
            chosen_asset_token=data.get("chosen_asset_token"),
            chosen_candidate_id=data.get("chosen_candidate_id"),
            user_visible_label=data.get("user_visible_label", ""),
            source=data.get("source", "frontend_character_selector"),
            new_query_text=data.get("new_query_text"),
            fallback_description=data.get("fallback_description"),
            created_at=datetime.now(timezone.utc).isoformat(),
        )

        # ── 验证（需要 resolver output，这里用一个空的） ──
        from anima_family.external_asset_resolver import ResolverOutput
        resolver_output = ResolverOutput()

        accepted, reason, updated = c4["validate_user_decision"](decision, resolver_output)

        result = {
            "accepted": accepted,
            "reason": reason,
            "requires_reverify": decision.requires_reverify,
            "updated_anchor": updated,
            "diagnostics": {
                "decision_type": decision.decision_type,
                "source": decision.source,
                "validated_at": datetime.now(timezone.utc).isoformat(),
            },
        }

        if not accepted:
            return jsonify(result), 422

        return jsonify(result)

    except Exception as exc:
        current_app.logger.exception("Character resolution decision failed")
        return jsonify({"error": str(exc)}), 500


# ══════════════════════════════════════════════════════════════════════════════
# GET /api/anima/runs/<run_id>/character-resolution-diagnostics
# ══════════════════════════════════════════════════════════════════════════════

@character_resolution_bp.route('/anima/runs/<run_id>/character-resolution-diagnostics', methods=['GET'])
def character_resolution_diagnostics(run_id: str):
    """获取指定 run 的批处理诊断报告。

    用于 Agent 巡检和用户复盘。
    """
    try:
        c4 = _get_c4_module()

        # 从 unknown query log 读取（仅审计用途）
        from anima_family.resolution_interaction.batch_diagnostics import read_unknown_character_query_log

        log_path = os.path.join(
            current_app.instance_path,
            "unknown_character_queries.jsonl",
        )

        unknown_entries = read_unknown_character_query_log(log_path)

        # 构建一个占位 diagnostics
        diag = c4["BatchResolutionDiagnostics"](
            mode="batch",
            fallback_used=len(unknown_entries) > 0,
            unknown_character_query_log_written=os.path.exists(log_path),
            safe_to_continue=True,
            agent_summary=f"{len(unknown_entries)} unknown queries in log",
            generated_at=datetime.now(timezone.utc).isoformat(),
            run_id=run_id,
        )

        return jsonify({
            "run_id": run_id,
            "diagnostics": diag.to_dict(),
            "unknown_query_log_entries": unknown_entries,
            "note": "unknown_character_query_log is WRITE-ONLY. This endpoint is for audit only.",
        })

    except Exception as exc:
        current_app.logger.exception("Diagnostics retrieval failed")
        return jsonify({"error": str(exc)}), 500
