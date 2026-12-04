"""Node 2 — Anima Renderer + Linter 插件

渲染层：AnimaAssemblyPlan → final positive/negative prompt。
内含: C3 identity/creative conflict → render_package + lint → C2 fidelity validation → C5 patrol
无 LLM，全确定性。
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


class AnimaRendererLinterInput(BaseModel):
    """Node 2 输入 — AnimaAssemblyPlan (来自 Node 1) + 可选画师标签。"""

    assembly_plan: Dict[str, Any] = Field(
        default_factory=dict,
        description="AnimaAssemblyPlan (来自 anima_intent_assembler)",
        json_schema_extra={"portType": "json"},
    )
    artist_style_tags: List[str] = Field(
        default_factory=list,
        description="用户选择的画师风格标签 (@artist_name 格式，来自外部词典)",
        json_schema_extra={"portType": "json"},
    )


class AnimaRendererLinterOutput(BaseModel):
    """Node 2 输出 — 最终 prompt 对 + 全套诊断报告。"""

    positive_prompt: str = Field(
        default="",
        description="最终正向提示词",
        json_schema_extra={"portType": "text"},
    )
    negative_prompt: str = Field(
        default="",
        description="最终负向提示词",
        json_schema_extra={"portType": "text"},
    )
    generation_settings: Dict[str, Any] = Field(
        default_factory=dict,
        description="生成设置 (尺寸/步数/CFG 等)",
        json_schema_extra={"portType": "json"},
    )
    lint_report: Dict[str, Any] = Field(
        default_factory=dict,
        description="Lint 报告 (12 规则硬门控)",
        json_schema_extra={"portType": "json", "defaultPinned": False},
    )
    fidelity_report: Dict[str, Any] = Field(
        default_factory=dict,
        description="C2 保真度验证报告 (token slot 完整性)",
        json_schema_extra={"portType": "json", "defaultPinned": False},
    )
    patrol_report: Dict[str, Any] = Field(
        default_factory=dict,
        description="C5 巡逻报告 (L0 确定性归因)",
        json_schema_extra={"portType": "json", "defaultPinned": False},
    )
    pipeline_status: str = Field(
        default="NOT_RUN",
        description="管线执行状态",
        json_schema_extra={"portType": "text", "defaultPinned": False},
    )


class AnimaRendererLinterPlugin(PluginBase):
    """Anima 渲染器与 Linter (Node 2)

    确定性渲染 + lint + C2 fidelity 验证 + C3 conflict + C5 patrol。
    不调用 LLM，不输出 text_g / text_l / BREAK。
    产出标准 anima positive/negative prompt 对。
    """

    @property
    def metadata(self) -> PluginMetadata:
        return PluginMetadata(
            name="anima_renderer_linter",
            display_name="提示词生成（ANIMA）",
            version="0.2.2",
            author="L-Port Team",
            description="将组装计划渲染为最终正负提示词对（含规则硬校验）。",
            tags=["Anima", "Renderer", "Linter", "VB"],
            category="plugin",
            role="process",
        )

    def get_input_schema(self) -> type[BaseModel]:
        return AnimaRendererLinterInput

    def get_output_schema(self) -> type[BaseModel]:
        return AnimaRendererLinterOutput

    def get_parameter_config(self) -> Dict[str, PluginParameterConfig]:
        return {
            "assembly_plan": PluginParameterConfig(
                pinnable=True, importance=10, default_pinned=True,
            ),
            "artist_style_tags": PluginParameterConfig(
                pinnable=True, importance=8, default_pinned=False,
            ),
        }

    async def execute(self, inputs: Dict[str, Any], context: Dict[str, Any]) -> Dict[str, Any]:
        assembly_plan_dict = inputs.get("assembly_plan") or {}
        artist_tags = inputs.get("artist_style_tags") or []

        if not assembly_plan_dict or assembly_plan_dict.get("error"):
            error_detail = (assembly_plan_dict or {}).get("detail", "empty assembly_plan")
            _logger.warning("[Node 2] Invalid assembly_plan — skipping: %s", error_detail)
            return {
                "positive_prompt": "",
                "negative_prompt": "",
                "generation_settings": {},
                "lint_report": {"status": "SKIPPED", "reason": error_detail},
                "fidelity_report": {},
                "patrol_report": {},
                "pipeline_status": "SKIPPED_INVALID_PLAN",
            }

        from .schemas.anima_schemas import AnimaAssemblyPlan, FidelityPin
        from .nodes import render_package
        from .fidelity import validate_fidelity
        from .identity_creative_conflict import resolve_identity_creative_conflict
        from .patrol import collect_patrol
        from .config import get_renderer_config

        case_id = context.get("session_id", "unknown")[:32]

        try:
            # ── 反序列化 assembly_plan ─────────────────────────────
            plan = AnimaAssemblyPlan(**assembly_plan_dict)

            # Fixup: 递归还原 @dataclass — Pydantic v2 不会自动将嵌套 dict
            # 转为 stdlib @dataclass。AnimaAssemblyPlan 全链都是 @dataclass，
            # JSON 序列化/反序列化后嵌套对象全变 dict，必须递归还原。
            # 注意: schemas 文件用了 from __future__ import annotations，
            # 导致 _dc.fields() 返回字符串类型名，需 typing.get_type_hints() 解析。
            import dataclasses as _dc
            import typing as _t

            def _from_dict(_cls: type, _data):
                """递归将 dict 转为 @dataclass 实例。"""
                if not isinstance(_data, dict):
                    return _data
                if not _dc.is_dataclass(_cls):
                    return _data
                _hints = _t.get_type_hints(_cls)
                _kwargs = {}
                for _f in _dc.fields(_cls):
                    _key = _f.name
                    if _key not in _data:
                        continue
                    _raw = _data[_key]
                    _ft = _hints.get(_key, _f.type)
                    # 处理 List[SomeDataclass] / list[SomeDataclass]
                    _origin = _t.get_origin(_ft)
                    if _origin is list and isinstance(_raw, list):
                        _args = _t.get_args(_ft)
                        _item_type = _args[0] if _args else None
                        if _item_type and _dc.is_dataclass(_item_type):
                            _kwargs[_key] = [_from_dict(_item_type, _item) for _item in _raw]
                        else:
                            _kwargs[_key] = _raw
                    elif _dc.is_dataclass(_ft) and isinstance(_raw, dict):
                        _kwargs[_key] = _from_dict(_ft, _raw)
                    else:
                        _kwargs[_key] = _raw
                return _cls(**_kwargs)

            plan = _from_dict(AnimaAssemblyPlan, assembly_plan_dict)

            # ── 注入 artist tags ───────────────────────────────────
            if artist_tags and plan.style_strategy:
                for tag in artist_tags:
                    formatted = tag.strip()
                    if formatted and not formatted.startswith("@"):
                        formatted = "@" + formatted
                    if formatted and formatted not in plan.style_strategy.artist_tags:
                        plan.style_strategy.artist_tags.append(formatted)

            # ── C3: Identity / Creative Conflict ────────────────────
            fidelity_pins_raw = assembly_plan_dict.get("fidelity_pins", [])
            resolved_anchors_raw: List[Dict[str, Any]] = []
            for subject in plan.subject_blocks:
                if hasattr(subject, 'character_anchor') and subject.character_anchor:
                    resolved_anchors_raw.append({
                        "raw_user_mention": subject.character_anchor.name or "",
                        "anchor_id": subject.character_anchor.name or "",
                    })

            if resolved_anchors_raw:
                _logger.info("[Node 2 / C3] Resolving identity/creative conflicts...")
                try:
                    c3_plan, c3_reports, _c3_tag_roles = resolve_identity_creative_conflict(
                        plan=plan,
                        resolved_anchors=resolved_anchors_raw,
                    )
                    plan = c3_plan
                    _logger.info("[Node 2 / C3] Conflict resolution: %d report(s)", len(c3_reports))
                except Exception as e:
                    _logger.warning("[Node 2 / C3] Conflict resolution failed (non-fatal): %s", e)

            # ── Node 2: Render + Lint ──────────────────────────────
            renderer_config = get_renderer_config()
            render_pkg = render_package(
                plan,
                case_id=case_id,
                config=renderer_config,
            )

            lint_status = render_pkg.lint_report.status
            _logger.info(
                "[Node 2] Render complete: lint=%s, errors=%d, pos=%d chars, neg=%d chars",
                lint_status,
                len(render_pkg.lint_report.errors),
                len(render_pkg.positive_prompt),
                len(render_pkg.negative_prompt),
            )

            # ── C2: Post-render Fidelity Validation ─────────────────
            fidelity_report: Dict[str, Any] = {}
            if fidelity_pins_raw:
                fpins = [FidelityPin(**p) for p in fidelity_pins_raw]
                ftrace = list(plan.fidelity_trace) if hasattr(plan, 'fidelity_trace') and plan.fidelity_trace else []
                fidelity_validation = validate_fidelity(
                    render_pkg.positive_prompt,
                    render_pkg.negative_prompt,
                    fpins,
                    ftrace,
                )
                fidelity_report = fidelity_validation.to_dict()
                render_pkg.fidelity_report = fidelity_validation
                _logger.info(
                    "[Node 2 / C2] Fidelity: %s (%d violation(s))",
                    fidelity_validation.status, len(fidelity_validation.violations),
                )

            # ── C5: Patrol ──────────────────────────────────────────
            patrol_report: Dict[str, Any] = {}
            try:
                patrol = collect_patrol(
                    resolved_anchors=resolved_anchors_raw,
                    fidelity_report=fidelity_validation if fidelity_pins_raw else None,
                    c3_reports=c3_reports if 'c3_reports' in dir() else None,
                    run_id=case_id,
                )
                patrol_report = patrol.to_dict()
                _logger.info("[Node 2 / C5] Patrol: %d issue(s), status=%s",
                             len(patrol.issues), patrol.patrol_status)
            except Exception as e:
                _logger.warning("[Node 2 / C5] Patrol failed (non-fatal): %s", e)
                patrol_report = {"error": str(e)}

            pipeline_status = "SUCCESS" if lint_status != "FAIL" else "BLOCKED_BY_LINTER"

            return {
                "positive_prompt": render_pkg.positive_prompt,
                "negative_prompt": render_pkg.negative_prompt,
                "generation_settings": _dc.asdict(render_pkg.generation_settings) if _dc.is_dataclass(render_pkg.generation_settings) else (render_pkg.generation_settings.to_dict() if hasattr(render_pkg.generation_settings, 'to_dict') else {}),
                "lint_report": _dc.asdict(render_pkg.lint_report) if _dc.is_dataclass(render_pkg.lint_report) else {},
                "fidelity_report": fidelity_report,
                "patrol_report": patrol_report,
                "pipeline_status": pipeline_status,
            }

        except Exception as e:
            _logger.exception("[Node 2] Render failed: %s", e)
            return {
                "positive_prompt": "",
                "negative_prompt": "",
                "generation_settings": {},
                "lint_report": {"status": "ERROR", "error": str(e)},
                "fidelity_report": {},
                "patrol_report": {},
                "pipeline_status": f"PIPELINE_ERROR: {e}",
            }
