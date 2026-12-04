"""Blueprint to SDXL Prompt Plugin - 蓝图转SDXL正/负向标签提示词

按 node_io_contract.md §4 实现。
v2.0: 4 个 text 输出（正/负向 × text_g/text_l）+ safety_report。
"""

from pydantic import BaseModel, Field
from typing import Dict, Any, List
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
from .core.skill_loader import SkillLoader
from .core.tag_aligner import run_tag_aligner as _run_tag_aligner
from .core.assembler import assemble as _assemble
from .core.token_chunker import chunk_with_break as _chunk_with_break
from .core.linter import lint as _lint, build_negative as _build_negative

_ALLOWED_TASK_MODES = frozenset({
    "general", "character_design", "composition_pose",
    "style_reference", "scene_environment", "edit_base",
    "comic",
})


class BlueprintToSDXLInput(BaseModel):
    """输入 Schema - 按 node_io_contract.md §4.2"""
    visual_blueprint: Dict[str, Any] = Field(
        description="SlimBlueprintIR v2.0 (meta + dimension_narratives + key_concepts)",
        json_schema_extra={"portType": "json"},
    )
    selected_loras: List[Dict[str, Any]] = Field(
        default_factory=list,
        description="LoRA 列表（LoraCard 投影），由 LoraSelectorControl 控件产出",
        json_schema_extra={"portType": "lora_selector"},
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
    language: str = Field(
        default="zh",
        description="输出语言",
        json_schema_extra={
            "portType": "enum",
            "options": [
                {"label": "中文", "value": "zh"},
                {"label": "English", "value": "en"},
            ],
        },
    )
    enable_glossary_tool: bool = Field(
        default=True,
        description="启用词库预检索（TagAligner 查词库对齐 tag，质量更高）",
        json_schema_extra={"portType": "boolean"},
    )
    enable_post_check: bool = Field(
        default=True,
        description="启用 Linter 校验（危险词/冲突检测）",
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


class BlueprintToSDXLOutput(BaseModel):
    """输出 Schema — 4 个 text 输出（正/负向 × G/L） + safety_report

    SDXL CLIPTextEncodeSDXL 节点需要 text_g (CLIP-G 全局语义) 和 text_l (CLIP-L 局部细节)。
    当前版本 text_g 与 text_l 内容相同，各分正负。
    """
    positive_text_g: str = Field(
        default="",
        description="正向提示词 CLIP-G（全局语义）",
        json_schema_extra={"portType": "text"},
    )
    positive_text_l: str = Field(
        default="",
        description="正向提示词 CLIP-L（局部细节）",
        json_schema_extra={"portType": "text"},
    )
    negative_text_g: str = Field(
        default="",
        description="负向提示词 CLIP-G（全局语义）",
        json_schema_extra={"portType": "text"},
    )
    negative_text_l: str = Field(
        default="",
        description="负向提示词 CLIP-L（局部细节）",
        json_schema_extra={"portType": "text"},
    )
    safety_report: Dict[str, Any] = Field(
        default_factory=dict,
        description="SDXL 风险词扫描报告（post_scan），独立于 prompt",
        json_schema_extra={"portType": "json", "defaultPinned": False},
    )


class BlueprintToSDXLPlugin(PluginBase):
    def __init__(self):
        super().__init__()
        self.llm_client = LLMClient()
        self.skill_loader = SkillLoader()

    @property
    def metadata(self) -> PluginMetadata:
        return PluginMetadata(
            name="blueprint_to_sdxl",
            display_name="提示词生成（SDXL）",
            version="1.0.0",
            author="L-Port Team",
            description="将视觉蓝图 IR 转写为 SDXL 可消费的英文标签提示词（含风险词扫描）。",
            tags=["蓝图", "Translator", "SDXL", "AI绘画", "VB", "VB_翻译"],
            category="plugin",
            role="process",
        )

    def get_input_schema(self) -> type[BaseModel]:
        llm_field = BlueprintToSDXLInput.model_fields["llm_config_id"]
        if llm_field.json_schema_extra:
            llm_field.json_schema_extra["options"] = self.llm_client.get_llm_config_options()
        llm_field.default = self.llm_client.get_default_llm_config_id()
        return BlueprintToSDXLInput

    def get_output_schema(self) -> type[BaseModel]:
        return BlueprintToSDXLOutput

    def get_parameter_config(self) -> Dict[str, PluginParameterConfig]:
        return {
            "visual_blueprint": PluginParameterConfig(pinnable=True, importance=10, default_pinned=True),
            "selected_loras": PluginParameterConfig(pinnable=True, importance=9, default_pinned=True),
            "llm_config_id": PluginParameterConfig(pinnable=True, importance=9, default_pinned=False),
            "language": PluginParameterConfig(pinnable=True, importance=7, default_pinned=False),
            "task_mode_override": PluginParameterConfig(pinnable=True, importance=6, default_pinned=False),
            "enable_glossary_tool": PluginParameterConfig(pinnable=True, importance=5, default_pinned=False),
            "enable_post_check": PluginParameterConfig(pinnable=True, importance=4, default_pinned=False),
            "skill_tier": PluginParameterConfig(pinnable=True, importance=2, default_pinned=False, advanced=True),
        }

    async def execute(self, inputs: Dict[str, Any], context: Dict[str, Any]) -> Dict[str, Any]:
        """执行 Blueprint to SDXL 翻译管线（重构后 v2.0）。

        Pipeline:
        1. 校验输入
        2. ContextPrep → 准备上下文（IR + LoRA 约束 + 词库预检索）
        3. TagAligner → 唯一 LLM 调用 → SemanticPlan
        4. Assembler → SemanticPlan → tag 序列 + LoRA trigger 注入
        5. TokenChunker → 75-token 分 chunk
        6. NegativeBuilder → 按 task_mode 构建负向
        7. Linter → 确定性校验（危险词/冲突/格式），不触发 LLM 重试
        8. 返回 5 端口输出
        """
        import logging as _logging
        _logger = _logging.getLogger(__name__)

        visual_blueprint = inputs.get("visual_blueprint", {})
        selected_loras = inputs.get("selected_loras", [])
        llm_config_id = inputs.get("llm_config_id", "")
        language = inputs.get("language", "zh")
        enable_glossary = inputs.get("enable_glossary_tool", True)
        enable_post_check = inputs.get("enable_post_check", True)
        skill_tier_override = inputs.get("skill_tier", "auto")

        task_mode_override = inputs.get("task_mode_override", "").strip()
        ir_task_mode = visual_blueprint.get("meta", {}).get("task_mode", "general")
        effective_task_mode = task_mode_override if task_mode_override else ir_task_mode

        if effective_task_mode not in _ALLOWED_TASK_MODES:
            raise ValueError(
                f"非法 task_mode: {effective_task_mode!r}，"
                f"允许值: {sorted(_ALLOWED_TASK_MODES)}"
            )

        if not visual_blueprint:
            return self._error_output("visual_blueprint 为空")

        try:
            llm_config = self.llm_client.get_llm_config_from_db(llm_config_id)
        except Exception as e:
            return self._error_output(f"LLM 配置获取失败: {e}")

        _logger.info(
            "[blueprint_to_sdxl] task_mode=%s lora_count=%d glossary=%s language=%s",
            effective_task_mode, len(selected_loras), enable_glossary, language,
        )

        # ── Phase 2: TagAligner (唯一 LLM 调用) ──
        try:
            plan = await _run_tag_aligner(
                visual_blueprint=visual_blueprint,
                selected_loras=selected_loras,
                llm_config=llm_config,
                skill_loader=self.skill_loader,
                llm_client=self.llm_client,
                enable_glossary=enable_glossary,
                language=language,
                task_mode_override=task_mode_override,
            )
        except Exception as e:
            _logger.error("[blueprint_to_sdxl] TagAligner 失败: %s", e)
            return self._error_output(f"TagAligner LLM 调用失败: {e}")

        # ── Phase 3: Assembler ──
        assembled = _assemble(plan, selected_loras)
        positive_g = assembled["positive_text_g"]
        positive_l = assembled["positive_text_l"]

        # ── Phase 3: TokenChunker ──
        anchors = [s.anchor for s in plan.main_subjects if s.anchor]
        positive_g = _chunk_with_break(positive_g, anchors=anchors)
        positive_l = _chunk_with_break(positive_l, anchors=anchors)

        # ── Phase 4: NegativeBuilder ──
        has_text = bool(plan.text_elements)
        negative = _build_negative(
            effective_task_mode,
            has_text_elements=has_text,
            extra_negative=plan.negative_tags,
        )

        # ── Phase 4: Linter ──
        safety_report: Dict[str, Any] = {
            "source": "sdxl_linter",
            "status": "disabled",
            "issue_count": 0,
            "warning_count": 0,
            "action": "allow",
            "message": "Linter 已关闭（enable_post_check=False）",
        }
        if enable_post_check:
            lora_triggers = plan.hard_constraints.lora_triggers
            safe_faces = plan.hard_constraints.safe_face_description_sdxl
            lint_result = _lint(
                positive_g,
                negative,
                has_text_elements=has_text,
                lora_triggers=lora_triggers,
                safe_face_descriptions=safe_faces,
            )
            safety_report = lint_result.to_dict()
            safety_report["source"] = "sdxl_linter"
            safety_report["action"] = "block" if not lint_result.valid else "allow"

        _logger.info(
            "[blueprint_to_sdxl] 完成: positive_g=%d chars positive_l=%d chars "
            "negative=%d chars chunks=%d linter=%s",
            len(positive_g), len(positive_l), len(negative),
            positive_g.count("BREAK") + 1,
            safety_report.get("status", "?"),
        )

        return {
            "positive_text_g": positive_g,
            "positive_text_l": positive_l,
            "negative_text_g": negative,
            "negative_text_l": negative,
            "safety_report": safety_report,
        }

    def _build_user_prompt(self, ir: Dict[str, Any], language: str, *, effective_task_mode: str | None = None) -> str:
        """将 SlimBlueprintIR v2.0 序列化为 LLM 可读的英文标签导向格式。

        v2.0: panoramic_narrative → director_notes 维度；fact_card → key_concepts。
        """
        if effective_task_mode is None:
            effective_task_mode = ir.get("meta", {}).get("task_mode", "general")
        parts = []

        dims = ir.get("dimension_narratives", {})

        # 创作概要 — director_notes 替代旧 panoramic_narrative
        director_notes = dims.get("director_notes", {})
        if director_notes:
            cn = director_notes.get("cn", "")
            en = director_notes.get("en", "")
            if cn or en:
                parts.append("## 创作概要 (Director Notes) [P0 HIGHEST PRIORITY]")
                if en:
                    parts.append(f"EN: {en}")
                if cn:
                    parts.append(f"CN (ref): {cn}")

        # 维度叙事
        parts.append("")
        parts.append("## Dimension Narratives")
        dim_keys = [
            "character", "body", "clothing", "pose", "expression",
            "composition", "scene", "lighting", "object", "style", "quality",
            "artist", "franchise", "other", "relationship",
        ]
        for key in dim_keys:
            d = dims.get(key, {})
            cn = d.get("cn", "") if d else ""
            en = d.get("en", "") if d else ""
            if cn or en:
                line = f"- {key}:"
                if en:
                    line += f" EN={en}"
                if cn:
                    line += f" CN={cn}"
                parts.append(line)

        # 关键概念 — 替代旧 fact_card
        kcs = ir.get("key_concepts", [])
        if kcs:
            parts.append("")
            parts.append("## Key Concepts — 概念骨架，对齐 tag 时优先覆盖")
            # 按维度分组
            by_dim: dict = {}
            for kc in kcs:
                dim = kc.get("dimension", "other")
                by_dim.setdefault(dim, []).append(kc)
            for dim, concepts in by_dim.items():
                parts.append(f"  [{dim}]")
                for c in concepts:
                    cn = c.get("text_cn", "")
                    en = c.get("text_en", "")
                    importance = c.get("importance", "")
                    source = c.get("source", "")
                    entry = f"    - [{importance}] {cn}"
                    if en:
                        entry += f" (EN: {en})"
                    if source:
                        entry += f" [source:{source}]"
                    parts.append(entry)
        else:
            parts.append("")
            parts.append("## Key Concepts: null（从 Dimension Narratives 中提取标签）")

        meta = ir.get("meta", {})
        parts.append("")
        parts.append(f"## Meta: source_type={meta.get('source_type')}, task_mode={effective_task_mode}")

        return "\n".join(parts)

    @staticmethod
    def _default_negative() -> str:
        """SDXL 通用负向提示词，作为 LLM 未提供 negative 时的回退。"""
        return (
            "low quality, worst quality, blurry, distorted, deformed, "
            "bad anatomy, jpeg artifacts, watermark, text, signature"
        )

    @staticmethod
    def _parse_positive_negative(raw: str) -> tuple:
        """从 LLM 响应中解析 positive 和 negative 字段。

        正常路径：LLM 返回 {"positive": "...", "negative": "..."}
        回退：整段文本作为 positive，使用默认 negative。
        """
        import json as _json
        s = raw.strip()
        if s.startswith("{") and s.endswith("}"):
            try:
                obj = _json.loads(s)
                if isinstance(obj, dict):
                    pos = str(obj.get("positive") or "").strip()
                    neg = str(obj.get("negative") or "").strip()
                    if pos:
                        return pos, neg or BlueprintToSDXLPlugin._default_negative()
            except (_json.JSONDecodeError, ValueError):
                pass
        # Fallback: entire text as positive
        return s, BlueprintToSDXLPlugin._default_negative()

    def _error_output(self, error_msg: str) -> Dict[str, Any]:
        return {
            "positive_text_g": "",
            "positive_text_l": "",
            "negative_text_g": "",
            "negative_text_l": "",
            "safety_report": {
                "source": "sdxl_post_scan",
                "status": "fail",
                "hits": [],
                "action": "block",
                "message": error_msg,
            },
        }


if __name__ == "__main__":
    import asyncio
    import json
    import argparse

    parser = argparse.ArgumentParser()
    parser.add_argument("--json", type=str, help="JSON input")
    args = parser.parse_args()

    if args.json:
        inputs = json.loads(args.json)
        plugin = BlueprintToSDXLPlugin()
        result = asyncio.run(plugin.execute(inputs, {}))
        print(json.dumps(result, ensure_ascii=False, indent=2))
