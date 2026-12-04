"""
blueprint_critic 插件

LLM 驱动的 VisualBlueprintIR 逻辑审查节点。
对清洗后的 IR 执行四维语义审查：空间物理/穿搭常识/语境一致性/审美词汇升维。

管线位置：vision_blueprint → blueprint_sanitizer → blueprint_critic → translator
"""

from datetime import datetime, timezone
from pydantic import BaseModel, Field
from typing import Any, Dict, Optional
import sys
from pathlib import Path

plugins_path = Path(__file__).parent.parent
if str(plugins_path) not in sys.path:
    sys.path.insert(0, str(plugins_path))

from base import PluginBase, PluginMetadata, PluginParameterConfig

try:
    from app.plugins.functional.common.llm.llm_client import LLMClient, DEFAULT_REQUESTED_MAX_TOKENS
except ImportError:
    from functional.common.llm.llm_client import LLMClient, DEFAULT_REQUESTED_MAX_TOKENS
from .core.skill_loader import SkillLoader
from .core.critic_builder import build_critic_output, run_deterministic_pre_scan


class BlueprintCriticInput(BaseModel):
    """输入 Schema — 一个 IR + LLM 配置 + 四维度开关。"""

    visual_blueprint: Dict[str, Any] = Field(
        description="待审查的视觉蓝图 IR（来自 Sanitizer 或上游节点）",
        json_schema_extra={"portType": "json"},
    )

    llm_config_id: str = Field(
        default="",
        description="LLM 配置",
        json_schema_extra={"portType": "enum", "options": []},
    )

    language: str = Field(
        default="zh",
        description="报告语言",
        json_schema_extra={
            "portType": "enum",
            "options": [
                {"label": "中文", "value": "zh"},
                {"label": "English", "value": "en"},
            ],
        },
    )

    enable_spatial_logic: bool = Field(
        default=True,
        description="启用空间/物理逻辑审查（左右互搏）",
        json_schema_extra={"portType": "boolean"},
    )

    enable_anatomy_check: bool = Field(
        default=True,
        description="启用解剖与穿搭常识审查（强行嫁接）",
        json_schema_extra={"portType": "boolean"},
    )

    enable_context_consistency: bool = Field(
        default=True,
        description="启用语境一致性与长尾幻觉审查",
        json_schema_extra={"portType": "boolean"},
    )

    enable_vocab_elevation: bool = Field(
        default=True,
        description="启用审美词汇升维（颗粒度升维）",
        json_schema_extra={"portType": "boolean"},
    )
    requested_max_tokens: Optional[int] = Field(
        default=None,
        ge=400, le=32000,
        description="输出 token 上限。留空则使用系统安全默认值。若输出被截断，可调高此值。",
    )


class BlueprintCriticOutput(BaseModel):
    """输出 Schema — 修正后 IR + 审查报告。"""

    visual_blueprint: Dict[str, Any] = Field(
        description="审查修正后的视觉蓝图 IR（schema 与输入完全一致）",
        json_schema_extra={"portType": "json"},
    )

    critic_report: Dict[str, Any] = Field(
        description="审查报告（含发现的问题、修正动作、词汇升维记录）",
        json_schema_extra={"portType": "json", "defaultPinned": False},
    )


class BlueprintCriticPlugin(PluginBase):
    """对 VisualBlueprintIR 执行 LLM 驱动的语义审查与修正。

    单一职责：基于纯文本逻辑和物理常识审查 IR 的语义一致性，并提升词汇质量。
    不做规则清洗（留给 blueprint_sanitizer），不做翻译（留给 blueprint_to_*）。
    """

    def __init__(self):
        super().__init__()
        self.llm_client = LLMClient()
        self.skill_loader = SkillLoader()

    @property
    def metadata(self) -> PluginMetadata:
        return PluginMetadata(
            name="blueprint_critic",
            display_name="蓝图审查",
            version="1.0.0",
            author="L-Port",
            description="LLM 驱动视觉蓝图逻辑审查：空间物理/穿搭常识/语境一致性/审美词汇升维。",
            tags=["蓝图", "审查", "逻辑校验", "AI绘画", "VB", "VB_处理"],
            category="plugin",
            role="process",
        )

    def get_input_schema(self) -> type[BaseModel]:
        llm_field = BlueprintCriticInput.model_fields["llm_config_id"]
        if llm_field.json_schema_extra:
            llm_field.json_schema_extra["options"] = self.llm_client.get_llm_config_options()
        llm_field.default = self.llm_client.get_default_llm_config_id()
        return BlueprintCriticInput

    def get_output_schema(self) -> type[BaseModel]:
        return BlueprintCriticOutput

    def get_parameter_config(self) -> Dict[str, PluginParameterConfig]:
        return {
            "visual_blueprint": PluginParameterConfig(
                pinnable=True,
                importance=10,
                default_pinned=True,
            ),
            "llm_config_id": PluginParameterConfig(
                pinnable=True,
                importance=9,
                default_pinned=False,
            ),
            "language": PluginParameterConfig(
                pinnable=True,
                importance=5,
                default_pinned=False,
            ),
            "enable_spatial_logic": PluginParameterConfig(
                pinnable=False,
                importance=3,
                default_pinned=False,
            ),
            "enable_anatomy_check": PluginParameterConfig(
                pinnable=False,
                importance=3,
                default_pinned=False,
            ),
            "enable_context_consistency": PluginParameterConfig(
                pinnable=False,
                importance=3,
                default_pinned=False,
            ),
            "enable_vocab_elevation": PluginParameterConfig(
                pinnable=False,
                importance=3,
                default_pinned=False,
            ),
            "requested_max_tokens": PluginParameterConfig(
                pinnable=True, importance=0, default_pinned=False, advanced=True,
            ),
        }

    async def execute(self, inputs: Dict[str, Any], context: Dict[str, Any]) -> Dict[str, Any]:
        """执行审查管线。

        1. 校验 visual_blueprint 存在
        2. 获取 LLM 配置
        3. 加载 skill，按开关裁剪维度
        4. 构建 user prompt（JSON dump IR）
        5. 调用 LLM（纯文本，json_object）
        6. 解析并校验响应
        7. 返回修正后 IR + 审查报告
        """
        import json as _json

        visual_blueprint = inputs.get("visual_blueprint")
        llm_config_id = inputs.get("llm_config_id", "")
        language = inputs.get("language", "zh")
        critique_only = inputs.get("critique_only", True)
        enable_spatial_logic = inputs.get("enable_spatial_logic", True)
        enable_anatomy_check = inputs.get("enable_anatomy_check", True)
        enable_context_consistency = inputs.get("enable_context_consistency", True)
        enable_vocab_elevation = inputs.get("enable_vocab_elevation", True)
        effective_requested = inputs.get("requested_max_tokens") or DEFAULT_REQUESTED_MAX_TOKENS

        import logging as _logging
        _critic_logger = _logging.getLogger(__name__)
        _critic_logger.warning(
            "[critic] ========== 接收输入 ==========\n"
            "  IR keys: %s | language: %s | llm_config_id: %s\n"
            "  dimensions: spatial=%s anatomy=%s context=%s vocab=%s",
            list(visual_blueprint.keys()) if isinstance(visual_blueprint, dict) else 'N/A',
            language, llm_config_id,
            enable_spatial_logic, enable_anatomy_check, enable_context_consistency, enable_vocab_elevation,
        )

        errors = []

        # Step 1: critique_only mode — run deterministic pre-scan, skip LLM
        if critique_only:
            kcs = visual_blueprint.get("key_concepts", []) if isinstance(visual_blueprint, dict) else []
            det_issues = run_deterministic_pre_scan(kcs)
            return {
                "visual_blueprint": visual_blueprint,
                "critic_report": {
                    "mode": "critique_only",
                    "total_issues": len(det_issues),
                    "pass_audit": all(
                        iss.get("severity") != "error" for iss in det_issues
                    ),
                    "issues": det_issues,
                    "summary": f"Deterministic pre-scan: {len(det_issues)} issue(s) found (no LLM invoked)",
                    "passthrough": True,
                },
                "diagnostics": {
                    "passthrough": True,
                    "critique_only": True,
                    "deterministic_pre_scan_issues": len(det_issues),
                },
                "errors": [],
            }

        # Step 1.5: 校验输入 IR 存在
        if not visual_blueprint or not isinstance(visual_blueprint, dict):
            errors.append("visual_blueprint 为空或格式错误")
            return self._error_output(visual_blueprint or {}, errors)

        # Step 2: 获取 LLM 配置
        try:
            llm_config = self.llm_client.get_llm_config_from_db(llm_config_id)
        except Exception as e:
            errors.append(f"LLM 配置获取失败: {e}")
            return self._error_output(visual_blueprint, errors)

        # Step 3: 加载 skill
        try:
            skill_content = self.skill_loader.load_skill(
                "LPORT_VISUAL_BLUEPRINT_STRUCTURAL_CRITIC_CRITIQUE_ONLY_v1.0"
            )
            if skill_content is None:
                errors.append("critic skill 文件未找到")
                return self._error_output(visual_blueprint, errors)

            system_prompt = skill_content.replace("{language}", language)

            # 按开关裁剪禁用维度
            dimension_sections = [
                ("## 维度一：空间与物理逻辑", enable_spatial_logic),
                ("## 维度二：解剖与穿搭常识", enable_anatomy_check),
                ("## 维度三：语境一致性与长尾幻觉", enable_context_consistency),
                ("## 维度四：审美词汇升维", enable_vocab_elevation),
            ]
            for marker, enabled in dimension_sections:
                if not enabled:
                    system_prompt = _remove_section(system_prompt, marker)

        except Exception as e:
            errors.append(f"Skill 加载失败: {e}")
            return self._error_output(visual_blueprint, errors)

        # Step 4: 构建 user prompt
        if language == "zh":
            user_prompt = (
                "请审查以下视觉蓝图 IR：\n\n"
                f"{_json.dumps(visual_blueprint, ensure_ascii=False, indent=2)}\n\n"
                "请按 skill 要求输出完整 JSON。"
            )
        else:
            user_prompt = (
                "Review the following Visual Blueprint IR:\n\n"
                f"{_json.dumps(visual_blueprint, ensure_ascii=False, indent=2)}\n\n"
                "Output the complete JSON as specified."
            )

        # Step 5: 调用 LLM
        try:
            raw_response, truncation_info, _ = await self.llm_client.call_api(
                llm_config=llm_config,
                system_prompt=system_prompt,
                user_prompt=user_prompt,
                requested_max_tokens=effective_requested,
            )

            if truncation_info:
                errors.append(truncation_info["hint"])
                return self._error_output(visual_blueprint, errors)

        except Exception as e:
            err_detail = getattr(e, "to_dict", None)
            errors.append(
                f"LLM 调用失败: {err_detail() if callable(err_detail) else str(e)}"
            )
            return self._error_output(visual_blueprint, errors)

        # Step 6: 解析响应
        try:
            from . import schemas as critic_schemas
            corrected_ir, critic_report = build_critic_output(
                raw_llm_response=raw_response,
                original_ir=visual_blueprint,
                schemas_module=critic_schemas,
            )
        except Exception as e:
            errors.append(f"审查结果解析失败: {e}")
            return self._error_output(visual_blueprint, errors)

        # 合并管线级错误到报告
        if errors:
            report_errors = critic_report.get("errors", [])
            if not isinstance(report_errors, list):
                report_errors = []
            report_errors.extend(errors)
            critic_report["errors"] = report_errors

        _critic_logger.warning(
            "[critic] ========== 输出结果 ==========\n"
            "  total_issues: %d | has_errors: %s | vocab_elevations: %d",
            critic_report.get("summary", {}).get("total_issues", 0),
            critic_report.get("summary", {}).get("has_errors", False),
            len(critic_report.get("vocab_elevations", [])),
        )
        return {
            "visual_blueprint": corrected_ir,
            "critic_report": critic_report,
        }

    def _error_output(self, original_ir: Dict[str, Any], errors: list) -> Dict[str, Any]:
        """降级模式：原样透传 IR，在 report.errors 中记录错误。"""
        return {
            "visual_blueprint": original_ir,
            "critic_report": {
                "summary": {"total_issues": 0, "has_errors": True},
                "issues": [],
                "vocab_elevations": [],
                "errors": errors,
            },
        }


def _remove_section(text: str, section_marker: str) -> str:
    """从 skill 文本中删除以 section_marker 开头的整个章节。

    章节由 "## " 标题界定。删除从 marker 到下一个 "## " 标题或文件末尾的内容。
    """
    import re
    pattern = re.escape(section_marker) + r".*?(?=\n## |\Z)"
    result = re.sub(pattern, "", text, count=1, flags=re.DOTALL)
    return result.strip()


# CLI 单跑入口
if __name__ == "__main__":
    import asyncio
    import json
    import argparse

    parser = argparse.ArgumentParser()
    parser.add_argument("--json", type=str, help="JSON input")
    args = parser.parse_args()

    if args.json:
        inputs = json.loads(args.json)
        plugin = BlueprintCriticPlugin()
        result = asyncio.run(plugin.execute(inputs, {}))
        print(json.dumps(result, ensure_ascii=False, indent=2))
