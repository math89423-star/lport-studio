"""
blueprint_sanitizer 插件

纯 Python 规则驱动的 VisualBlueprintIR 幻觉清洗节点。
单节点负责清洗，不做审查（审查由 blueprint_critic 负责）、不做翻译（翻译由 blueprint_to_* 负责）。

管线位置：vision_blueprint → blueprint_sanitizer → blueprint_critic → translator
"""

from pydantic import BaseModel, Field
from typing import Any, Dict
import sys
from pathlib import Path

plugins_path = Path(__file__).parent.parent
if str(plugins_path) not in sys.path:
    sys.path.insert(0, str(plugins_path))

from base import PluginBase, PluginMetadata, PluginParameterConfig


class BlueprintSanitizerInput(BaseModel):
    """输入 Schema — 一个 IR + 五个独立规则开关。"""

    visual_blueprint: Dict[str, Any] = Field(
        description="视觉蓝图 IR（来自 vision_blueprint 或 intent_blueprint）",
        json_schema_extra={"portType": "json"},
    )

    enable_phantom_props: bool = Field(
        default=True,
        description="清洗幽灵道具（手提包/手机/不明发光体等）",
        json_schema_extra={"portType": "boolean"},
    )

    enable_anatomy_check: bool = Field(
        default=True,
        description="清洗穿搭强迫症（赤足穿鞋/非机甲场景装义肢等）",
        json_schema_extra={"portType": "boolean"},
    )

    enable_entity_count: bool = Field(
        default=True,
        description="清理多余人称（entity_count=1 但 subjects>1）",
        json_schema_extra={"portType": "boolean"},
    )

    enable_environment_intrusion: bool = Field(
        default=True,
        description="清洗环境乱入（室外/抽象场景出现门窗天花板等）",
        json_schema_extra={"portType": "boolean"},
    )

    enable_sdxl_pollution: bool = Field(
        default=True,
        description="清洗 SDXL 污染词（blur/obscured/covered 等）",
        json_schema_extra={"portType": "boolean"},
    )


class BlueprintSanitizerOutput(BaseModel):
    """输出 Schema — 清洗后的 IR + 变更报告。"""

    visual_blueprint: Dict[str, Any] = Field(
        description="清洗后的视觉蓝图 IR",
        json_schema_extra={"portType": "json"},
    )

    sanitizer_report: Dict[str, Any] = Field(
        description="清洗报告（含每项变更的 rule/target/removed/reason）",
        json_schema_extra={"portType": "json", "defaultPinned": False},
    )


class BlueprintSanitizerPlugin(PluginBase):
    """对 VisualBlueprintIR 执行规则驱动的幻觉清洗。

    单一职责：只做"已知幻觉模式的规则清洗"（0 LLM 调用、0 VRAM）。
    不做逻辑审查（留给 blueprint_critic），不做翻译（留给 blueprint_to_*）。
    """

    @property
    def metadata(self) -> PluginMetadata:
        return PluginMetadata(
            name="blueprint_sanitizer",
            display_name="蓝图清洗",
            version="1.0.0",
            author="L-Port",
            description="规则驱动清洗 IR 幻觉（幽灵道具/穿搭异常/多余人称等），零 LLM 调用。",
            tags=["蓝图", "清洗", "幻觉修复", "AI绘画", "VB", "VB_处理"],
            category="plugin",
            role="process",
        )

    def get_input_schema(self) -> type[BaseModel]:
        return BlueprintSanitizerInput

    def get_output_schema(self) -> type[BaseModel]:
        return BlueprintSanitizerOutput

    def get_parameter_config(self) -> Dict[str, PluginParameterConfig]:
        return {
            "visual_blueprint": PluginParameterConfig(
                pinnable=True,
                importance=10,
                default_pinned=True,
            ),
            "enable_phantom_props": PluginParameterConfig(
                pinnable=False,
                importance=3,
                default_pinned=False,
            ),
            "enable_anatomy_check": PluginParameterConfig(
                pinnable=False,
                importance=3,
                default_pinned=False,
            ),
            "enable_entity_count": PluginParameterConfig(
                pinnable=False,
                importance=3,
                default_pinned=False,
            ),
            "enable_environment_intrusion": PluginParameterConfig(
                pinnable=False,
                importance=3,
                default_pinned=False,
            ),
            "enable_sdxl_pollution": PluginParameterConfig(
                pinnable=False,
                importance=3,
                default_pinned=False,
            ),
        }

    async def execute(self, inputs: Dict[str, Any], context: Dict[str, Any]) -> Dict[str, Any]:
        """执行清洗。"""
        from .core.sanitizer import SanitizerEngine

        blueprint = inputs["visual_blueprint"]

        config = {
            "phantom_props": inputs["enable_phantom_props"],
            "anatomy_forcing": inputs["enable_anatomy_check"],
            "entity_count": inputs["enable_entity_count"],
            "environment_intrusion": inputs["enable_environment_intrusion"],
            "sdxl_pollution": inputs["enable_sdxl_pollution"],
        }

        logger = __import__('logging').getLogger(__name__)
        logger.warning(
            "[sanitizer] ========== 接收输入 ==========\n"
            "  IR keys: %s | config: %s",
            list(blueprint.keys()) if isinstance(blueprint, dict) else 'N/A',
            {k: v for k, v in config.items() if v},
        )

        engine = SanitizerEngine()
        cleaned, report = engine.sanitize(blueprint, config)

        logger.warning(
            "[sanitizer] ========== 输出结果 ==========\n"
            "  total_changes: %d | changes: %s",
            report.get("total_changes", 0),
            report.get("changes", []),
        )
        return {
            "visual_blueprint": cleaned,
            "sanitizer_report": report,
        }
