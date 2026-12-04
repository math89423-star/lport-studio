"""Blueprint to Pony Prompt Plugin - 蓝图转 Pony/Illustrious tag 串

按 node_io_contract.md §4 实现（同 blueprint_to_cloud 结构）。
Phase 5: 完整管线（skill → LLM → prompt）。
Skill 转写自 SuliAnimeCreator illustration-prompt（借阅批准，见 skills 内出处注）。"""

"""实现壳：翻译管线见公共基类 FamilyTranslatorBase；skill 独立见 skills/。"""
from pydantic import BaseModel, Field
from typing import Dict, Any
import sys
from pathlib import Path

plugins_path = Path(__file__).parent.parent.parent.parent
if str(plugins_path) not in sys.path:
    sys.path.insert(0, str(plugins_path))

try:
    from visual_blueprint_system.common.family_translator_base import FamilyTranslatorBase
except ImportError:
    _vbs_root = Path(__file__).parent.parent
    if str(_vbs_root) not in sys.path:
        sys.path.insert(0, str(_vbs_root))
    from common.family_translator_base import FamilyTranslatorBase
from .core.skill_loader import SkillLoader

# 兼容旧引用（测试/外部）：白名单唯一来源见基类
_ALLOWED_TASK_MODES = FamilyTranslatorBase._ALLOWED_TASK_MODES
_ALLOWED_PROMPT_TASK_TYPES = FamilyTranslatorBase._ALLOWED_PROMPT_TASK_TYPES

class BlueprintToPonyInput(BaseModel):
    """输入 Schema - 按 node_io_contract.md §4.2"""
    visual_blueprint: Dict[str, Any] = Field(
        description="SlimBlueprintIR v2.0 (meta + dimension_narratives + key_concepts)",
        json_schema_extra={"portType": "json"},
    )
    llm_config_id: str = Field(
        default="",
        description="LLM 配置",
        json_schema_extra={"portType": "enum", "options": []},
    )
    task_mode_override: str = Field(
        default="",
        description="覆盖蓝图 task_mode（空表示继承）",
        json_schema_extra={
            "portType": "enum",
            "options": [
                {"label": "继承蓝图设置", "value": ""},
                {"label": "通用描述", "value": "general"},
                {"label": "角色设计", "value": "character_design"},
                {"label": "构图与姿态", "value": "composition_pose"},
                {"label": "漫画分格", "value": "comic"},
                {"label": "画风参考", "value": "style_reference"},
                {"label": "场景环境", "value": "scene_environment"},
            ],
        },
    )
    enable_post_check: bool = Field(
        default=True,
        description="启用风险词扫描",
        json_schema_extra={"portType": "boolean"},
    )
    skill_tier: str = Field(
        default="auto",
        description="Skill tier（auto=自动检测, strong=强模型脚手架, lite=弱模型脚手架）",
        json_schema_extra={
            "portType": "enum",
            "options": [
                {"label": "自动检测", "value": "auto"},
                {"label": "强模型 (strong)", "value": "strong"},
                {"label": "弱模型 (lite)", "value": "lite"},
            ],
        },
    )


class BlueprintToPonyOutput(BaseModel):
    """输出 Schema - 按 node_io_contract.md §4.3"""
    prompt: str = Field(
        description="生成的 Pony tag 串（干净，不含任何安全/审计文本）",
        json_schema_extra={"portType": "text"},
    )
    safety_report: Dict[str, Any] = Field(
        description="post_scan 安全扫描报告",
        json_schema_extra={"portType": "json", "defaultPinned": False},
    )

class BlueprintToPonyPlugin(FamilyTranslatorBase):
    """Pony 翻译（实现见公共基类 FamilyTranslatorBase；skill 独立见 skills/）。"""

    PLUGIN_NAME = "blueprint_to_pony"
    DISPLAY_NAME = "Pony 翻译"
    DESCRIPTION = "将视觉蓝图 IR 转写为 Pony 系可消费的标签串联提示词。"
    TAGS = ["蓝图", "Translator", "Pony", "AI绘画", "VB", "VB_翻译"]
    SKILL_NAME = "pony_translator"
    REQUESTED_MAX_TOKENS = 1200
    SUPPORTS_LANGUAGE = False
    SUPPORTS_TASK_TYPE = False
    INPUT_MODEL = BlueprintToPonyInput
    OUTPUT_MODEL = BlueprintToPonyOutput

    def __init__(self):
        super().__init__()
        # SkillLoader 靠调用栈帧定位 skills 目录，必须在此处实例化
        self.skill_loader = SkillLoader()


    def _build_user_prompt(self, ir: Dict[str, Any], language: str = "zh", *, effective_task_mode: str | None = None, task_type: str = "txt2img") -> str:
            """将 SlimBlueprintIR v2.0 序列化为 LLM 可读文本（同 cloud 口径）。"""
            if effective_task_mode is None:
                effective_task_mode = ir.get("meta", {}).get("task_mode", "general")
            parts = []
            dims = ir.get("dimension_narratives", {})

            director_notes = dims.get("director_notes", {})
            if director_notes:
                cn = director_notes.get("cn", "")
                en = director_notes.get("en", "")
                if cn or en:
                    parts.append("## 创作概要 (Director Notes) [P0 最高优先级]")
                    if cn:
                        parts.append(f"CN: {cn}")
                    if en:
                        parts.append(f"EN: {en}")

            parts.append("")
            parts.append("## 维度叙事")
            dim_labels = {
                "character": "角色", "body": "身体特征", "clothing": "服装",
                "pose": "姿态", "expression": "表情",
                "composition": "构图", "scene": "场景",
                "lighting": "光影", "object": "物体/道具",
                "style": "风格", "quality": "画质",
                "artist": "画师", "franchise": "IP/系列", "other": "其他",
                "relationship": "关系层（要素之间的关系，不是第二份要素清单）",
            }
            for key, label in dim_labels.items():
                d = dims.get(key, {})
                cn = d.get("cn", "") if d else ""
                en = d.get("en", "") if d else ""
                if cn or en:
                    parts.append(f"- {label}: CN={cn} | EN={en}")

            kcs = ir.get("key_concepts", [])
            if kcs:
                parts.append("")
                parts.append("## 关键概念 (Key Concepts)")
                for c in kcs:
                    cn = c.get("text_cn", "")
                    en = c.get("text_en", "")
                    entry = f"    - [{c.get('importance', '')}] {cn}"
                    if en:
                        entry += f" (EN: {en})"
                    parts.append(entry)

            meta = ir.get("meta", {})
            parts.append("")
            parts.append(f"## 元信息: source_type={meta.get('source_type')}, task_mode={effective_task_mode}")

            return "\n".join(parts)

if __name__ == "__main__":
    import asyncio
    import json
    import argparse

    parser = argparse.ArgumentParser()
    parser.add_argument("--json", type=str, help="JSON input")
    args = parser.parse_args()

    if args.json:
        inputs = json.loads(args.json)
        plugin = BlueprintToPonyPlugin()
        result = asyncio.run(plugin.execute(inputs, {}))
        print(json.dumps(result, ensure_ascii=False, indent=2))
