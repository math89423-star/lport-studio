"""PromptAssemble (PromptAssemble) — 消费 TagReviewIR，二次校验、组装、补缺、出 4 text。

SDXL_Translator_Rearchitecture_Plan.md §2.4 节点二。
负责所有修改 + 组装。canonical 校验红线在此执行 (§3.4)。

Phase 3 : Thin LLM → ConceptAssemblyIR → Deterministic Renderer → 4-text.
"""

from pydantic import BaseModel, Field
from typing import Dict, Any, List, Optional, Set, Tuple
import sys
import re
import json as _json
from pathlib import Path

plugins_path = Path(__file__).parent.parent.parent.parent
if str(plugins_path) not in sys.path:
    sys.path.insert(0, str(plugins_path))

from base import PluginBase, PluginMetadata, PluginParameterConfig

# P1-4.1: PromptAssemble input compaction (extracted to _compaction.py)
from ._compaction import (  # noqa: E402 — plugin module path setup above
    MAX_ACCEPT_TAGS_FOR_PROMPT_ASSEMBLE, MAX_MISS_ITEMS_FOR_PROMPT_ASSEMBLE,
    _CATEGORY_PRIORITY, _COUNT_TAG_PATTERNS,
    _tag_sort_priority, _compact_accept_tag, _compact_miss_tag,
    _compute_prompt_assemble_compaction,
)

# ── Phase 3 helper ──

def _dim_to_block(dimension: str) -> str:
    """Map TagReviewIR dimension → ConceptUnit block."""
    _DIM_BLOCK_MAP = {
        "character": "subject", "body": "appearance", "clothing": "clothing",
        "pose": "pose_action", "expression": "expression",
        "composition": "composition", "scene": "scene",
        "lighting": "lighting", "object": "scene",
        "style": "style", "quality": "quality",
    }
    return _DIM_BLOCK_MAP.get((dimension or "").lower(), "misc")


# ── Carryover split-call mapping tables (NODE5_CARRYOVER_FIX_COMMAND.md) ──

_CARRYOVER_TYPE_TO_UNIT_TYPE = {
    "art_direction": "descriptive_modifier",
    "scene_atmosphere": "scene_phrase",
    "composition_hint": "composition_modifier",
    "lighting_hint": "lighting_modifier",
    "style_hint": "style_modifier",
    "pose_direction": "pose_direction",
    "expression_direction": "expression_direction",
    "object_hint": "object_phrase",
    "descriptive_detail": "descriptive_modifier",
    "hard_visual_detail": "descriptive_modifier",
    "visual_detail": "descriptive_modifier",
}

_CARRYOVER_TYPE_TO_BLOCK = {
    "art_direction": "style",
    "scene_atmosphere": "scene",
    "composition_hint": "composition",
    "lighting_hint": "lighting",
    "style_hint": "style",
    "pose_direction": "pose_action",
    "expression_direction": "expression",
    "object_hint": "object_details",
    "descriptive_detail": "appearance",
    "hard_visual_detail": "appearance",
    "visual_detail": "appearance",
}

_STRENGTH_SALIENCE = {"strong": 140, "medium": 100, "soft": 60}
_STRENGTH_IMPORTANCE = {"strong": "important", "medium": "supporting", "soft": "decorative"}

_LEGAL_DIMS = {"character", "body", "clothing", "pose", "expression",
               "composition", "scene", "lighting", "object", "style", "quality"}


class PromptAssembleInput(BaseModel):
    """PromptAssemble 输入 — TagReviewIR + LoRA + 组装参数 + human-in-loop"""
    tag_review: Dict[str, Any] = Field(
        description="TagReviewIR — TagReviewIR 输出的结构化 tag 分类",
        json_schema_extra={"portType": "json"},
    )
    selected_loras: List[Dict[str, Any]] = Field(
        default_factory=list,
        description="LoRA 列表（AssetCard 投影），由 LoraSelectorControl 控件产出",
        json_schema_extra={"portType": "lora_selector"},
    )
    llm_config_id: str = Field(
        default="",
        description="LLM 配置",
        json_schema_extra={"portType": "enum", "options": []},
    )
    language: str = Field(
        default="en",
        description="输出语言",
        json_schema_extra={
            "portType": "enum",
            "options": [{"label": "English", "value": "en"}, {"label": "中文", "value": "zh"}],
        },
    )
    positive_word_budget_min: int = Field(
        default=120, description="正向 prompt 最小词数",
        json_schema_extra={"portType": "int"},
    )
    positive_word_budget_max: int = Field(
        default=260, description="正向 prompt 最大词数",
        json_schema_extra={"portType": "int"},
    )
    negative_word_budget_min: int = Field(
        default=30, description="负向 prompt 最小词数",
        json_schema_extra={"portType": "int"},
    )
    negative_word_budget_max: int = Field(
        default=80, description="负向 prompt 最大词数",
        json_schema_extra={"portType": "int"},
    )
    enable_post_check: bool = Field(
        default=True,
        description="启用 Linter 后置校验（危险词/冲突检测）",
        json_schema_extra={"portType": "boolean"},
    )
    checkpoint_profile: str = Field(
        default="vanilla_sdxl",
        description="Checkpoint prompt profile: vanilla_sdxl | pony_v6 | illustrious_noobai",
        json_schema_extra={
            "portType": "enum",
            "options": [
                {"label": "Vanilla SDXL", "value": "vanilla_sdxl"},
                {"label": "Pony V6", "value": "pony_v6"},
                {"label": "Illustrious / NoobAI", "value": "illustrious_noobai"},
            ],
        },
    )
    human_edits: Dict[str, Any] = Field(
        default_factory=dict,
        description="画师 human-in-loop 编辑约束: {force_include, force_exclude, force_replace, free_text_note}",
        json_schema_extra={"portType": "json"},
    )


class PromptAssembleOutput(BaseModel):
    """PromptAssemble 输出 — 4 text 端口 + safety_report

    输出端口静态不变: 始终这 5 个端口，不随输入参数变化。
    safety_report 报告流程状态，非内容审核 (§0.5)。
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
        description="流程状态报告（非内容审核）— ok / llm_fallback / canonical_block",
        json_schema_extra={"portType": "json"},
    )


class PromptAssemblePlugin(PluginBase):
    """节点二：PromptAssemble (PromptAssemble)

    Pipeline:
      1. 接收 TagReviewIR — 丢弃 wrong_tags，采纳 accept_tags
      2. 处理 unknown_tags（保留/降级/查证）
      3. 补 miss：按 TagReviewIR 指出的方向，补本地真实 tag
         ★ canonical 校验红线在此执行 (§3.4)
      4. PromptAssemble 组装规划 → tag 序列 + LoRA trigger + 排序/加权
      5. Linter（剔矛盾、近邻冲突；不做内容过滤）
      6. TokenChunker（75-token 分块）
      7. 输出 4 text + safety_report
    """

    def __init__(self):
        super().__init__()
        self._llm_client = None

    @property
    def llm_client(self):
        if self._llm_client is None:
            try:
                from app.plugins.functional.common.llm.llm_client import LLMClient
            except ImportError:
                from functional.common.llm.llm_client import LLMClient
            self._llm_client = LLMClient()
        return self._llm_client

    @llm_client.setter
    def llm_client(self, value):
        self._llm_client = value

    @property
    def metadata(self) -> PluginMetadata:
        return PluginMetadata(
            name="prompt_assemble",
            display_name="提示词组装",
            version="2.0.0",
            author="L-Port Team",
            description="消费标签审查结果，组装最终提示词（含规范校验）。",
            tags=["组装", "SDXL", "校验", "VB", "VB_标签"],
            category="plugin",
            role="process",
        )

    def get_input_schema(self) -> type[BaseModel]:
        llm_field = PromptAssembleInput.model_fields["llm_config_id"]
        if llm_field.json_schema_extra:
            llm_field.json_schema_extra["options"] = self.llm_client.get_llm_config_options()
        llm_field.default = self.llm_client.get_default_llm_config_id()
        return PromptAssembleInput

    def get_output_schema(self) -> type[BaseModel]:
        return PromptAssembleOutput

    def get_parameter_config(self) -> Dict[str, PluginParameterConfig]:
        return {
            "tag_review": PluginParameterConfig(pinnable=True, importance=10, default_pinned=True),
            "selected_loras": PluginParameterConfig(pinnable=True, importance=9, default_pinned=True),
            "llm_config_id": PluginParameterConfig(pinnable=True, importance=9, default_pinned=False),
            "language": PluginParameterConfig(pinnable=True, importance=7, default_pinned=False),
            "positive_word_budget_min": PluginParameterConfig(pinnable=True, importance=3, default_pinned=False, advanced=True),
            "positive_word_budget_max": PluginParameterConfig(pinnable=True, importance=3, default_pinned=False, advanced=True),
            "negative_word_budget_min": PluginParameterConfig(pinnable=True, importance=3, default_pinned=False, advanced=True),
            "negative_word_budget_max": PluginParameterConfig(pinnable=True, importance=3, default_pinned=False, advanced=True),
            "enable_post_check": PluginParameterConfig(pinnable=True, importance=4, default_pinned=False),
            "checkpoint_profile": PluginParameterConfig(pinnable=True, importance=9, default_pinned=True),
            "human_edits": PluginParameterConfig(pinnable=True, importance=8, default_pinned=False),
        }

    async def execute(self, inputs: Dict[str, Any], context: Dict[str, Any]) -> Dict[str, Any]:
        """执行组装管线（Phase 3 单路径，旧路径已删除）。"""
        import logging as _logging
        _logger = _logging.getLogger(__name__)

        return await self._execute_phase3(inputs, context)

    async def _prompt_assemble_llm(
        self, tag_review: dict, selected_loras: list, llm_config: dict,
        language: str, pos_budget: tuple, neg_budget: tuple,
        tag_review_ir_status: str = "ok",
        force_include: list = None,
        force_exclude: set = None,
        force_replace: dict = None,
        checkpoint_profile_name: str = "vanilla_sdxl",
    ) -> dict:
        """PromptAssemble: assemble TagReviewIR into SDXL prompt text.

        MCP tools (verify_canonical, search_by_concept, lookup_tag, fetch_wiki)
        are available for the LLM to verify tags and resolve miss directions.

        Human edits are injected as NON-NEGOTIABLE hard constraints in the system prompt.
        """
        import json as _json
        import logging as _logging
        _logger = _logging.getLogger(__name__)

        from sdxl_assets.glossary.src.mcp_tools import get_mcp_tools, MCPToolExecutor

        force_include = force_include or []
        force_exclude = force_exclude or set()
        force_replace = force_replace or {}

        mcp_executor = MCPToolExecutor()
        mcp_tools = get_mcp_tools()

        accept_tags_raw = tag_review.get("accept_tags", [])
        miss_tags_raw = tag_review.get("miss_tags", [])
        unknown_tags = tag_review.get("unknown_tags", [])

        # ── P1-4.1: Compact input for PromptAssemble ──
        compaction = self._compute_prompt_assemble_compaction(accept_tags_raw, miss_tags_raw)
        accept_tags = compaction["sent_accept_tags"]
        deferred_accept = compaction["deferred_accept_tags"]
        miss_tags = compaction["sent_miss_items"]
        deferred_miss = compaction["deferred_miss_items"]

        passthrough_raw = tag_review.get("passthrough", {}) or {}
        panorama = passthrough_raw.get("panoramic_narrative", {}) or passthrough_raw.get("director_notes", {})

        # Gap 1: notify PromptAssemble if TagReviewIR failed (data is unreviewed)
        tag_review_ir_warning = ""
        if tag_review_ir_status == "llm_failed":
            tag_review_ir_warning = (
                "\nIMPORTANT: TagReviewIR review failed. The accept_tags below are UNREVIEWED "
                "raw retrieval results (confidence=raw). Exercise extra caution — "
                "verify tags with lookup_tag before using them.\n"
            )

        # Gap 2: human_edits as NON-NEGOTIABLE hard constraints
        human_constraints = ""
        if force_include or force_exclude or force_replace:
            human_constraints = "\n## ARTIST HARD CONSTRAINTS (NON-NEGOTIABLE)\n"
            human_constraints += "The artist has made the following edits. You MUST follow them EXACTLY.\n"
            human_constraints += "These are NOT suggestions — they are requirements. Do NOT override, soften, or 'optimize' them.\n"
            if force_include:
                human_constraints += f"- MUST include these tags in the positive prompt: {', '.join(force_include)}\n"
            if force_exclude:
                human_constraints += f"- MUST NOT include these tags (artist removed them): {', '.join(sorted(force_exclude))}\n"
            if force_replace:
                replacements = ", ".join(f"{k}→{v}" for k, v in force_replace.items())
                human_constraints += f"- MUST apply these replacements: {replacements}\n"
            human_constraints += "\n"

        # ── Phase 2.5B: load system prompt from skill file ──
        OLD_SYSTEM_PROMPT_FALLBACK = (
            "You are an SDXL prompt assembly specialist. Your job is to take "
            "classified tags and assemble them into a clean, ordered prompt.\n\n"
            "Rules:\n"
            "- Use ONLY the canonical tags provided in accept_tags. Do NOT invent new tags.\n"
            "- All accept_tags have is_canonical=true — they are pre-verified local glossary entries.\n"
            "  Do NOT call verify_canonical on them. They are ALREADY verified.\n"
            "- If miss_tags are provided, use search_by_concept to find real canonical tags "
            "that match the suggested direction, then verify_canonical on each NEW candidate.\n"
            "- If uncertain about a tag's MEANING (not its existence), use lookup_tag.\n"
            "- Order: character→body→clothing→pose→expression→scene→lighting→style→quality\n"
            "- Output valid JSON with 'positive' and 'negative' fields.\n"
            "- Positive prompt: comma-separated canonical tags, sorted by category.\n"
            "- Negative prompt: standard quality negatives + any user-negated concepts.\n"
            "- 'note' fields on tags are for human auditors only. Do NOT read or act on them.\n"
            "CRITICAL: Only verify_canonical for NEW tags from miss resolution. "
            "Retrieved accept_tags are pre-verified (is_canonical=true)."
        )

        system_prompt_name = "old_hardcoded"
        system_prompt_version = "pre_phase2_5b"
        prompt_tier = "n/a"
        profile_context_str = ""

        try:
            from .core.skill_loader import SkillLoader
            loader = SkillLoader()
            # detect tier from llm_config
            model = (llm_config.get("model") or llm_config.get("model_name") or "").lower()
            provider = (llm_config.get("provider") or "").lower()
            lite_markers = {"mini", "haiku", "flash", "8b", "7b", "lite"}
            if any(m in model for m in lite_markers) or provider in ("local", "ollama", "llama"):
                tier = "lite"
            else:
                tier = "strong"
            prompt_tier = tier
            new_system = loader.load_skill("prompt_assemble", "en", tier=tier)
            if new_system:
                # Inject dynamic sections into the new system prompt
                dynamic_sections = ""
                if tag_review_ir_warning:
                    dynamic_sections += tag_review_ir_warning
                if human_constraints:
                    dynamic_sections += human_constraints
                if dynamic_sections:
                    system = new_system + dynamic_sections
                else:
                    system = new_system
                system_prompt_name = f"prompt_assemble.{tier}.en.md"
                system_prompt_version = "phase2_5b_prompt_contract_v1"
                _logger.info("[prompt_assemble] Loaded skill: %s (tier=%s)", system_prompt_name, tier)
            else:
                system = OLD_SYSTEM_PROMPT_FALLBACK + tag_review_ir_warning + human_constraints
                _logger.warning("[prompt_assemble] Skill file not found, using old hardcoded prompt")
        except Exception as e:
            system = OLD_SYSTEM_PROMPT_FALLBACK + tag_review_ir_warning + human_constraints
            _logger.warning("[prompt_assemble] SkillLoader failed: %s — using old hardcoded prompt", e)

        # ── Phase 2.5B: inject runtime fields into user prompt ──
        # Build profile_context for PromptAssemble
        try:
            from sdxl_assets.glossary.prompt_profiles import (
                get_auto_inject_set, get_protected_set,
                get_requires_explicit_intent_set, get_ambiguous_set,
            )
            auto_inject = get_auto_inject_set(checkpoint_profile_name)
            protected = get_protected_set(checkpoint_profile_name)
            explicit_intent = get_requires_explicit_intent_set(checkpoint_profile_name)
            ambiguous = get_ambiguous_set(checkpoint_profile_name)
            profile_context_parts = []
            if auto_inject:
                profile_context_parts.append(f"- auto_inject (code will inject): {', '.join(sorted(auto_inject))}")
            if protected:
                profile_context_parts.append(f"- protected (do not remove): {', '.join(sorted(protected))}")
            if explicit_intent:
                profile_context_parts.append(f"- explicit_intent_only (require evidence): {', '.join(sorted(explicit_intent))}")
            if ambiguous:
                profile_context_parts.append(f"- ambiguous (may collide): {', '.join(sorted(ambiguous))}")
            if profile_context_parts:
                profile_context_str = "\n".join(profile_context_parts)
        except Exception:
            pass

        user = (
            f"## checkpoint_profile: {checkpoint_profile_name}\n"
        )
        if profile_context_str:
            user += f"## profile_context\n{profile_context_str}\n"
        user += (
            f"## Compaction\n"
            f"sent_accept_count: {len(accept_tags)} / deferred_accept_count: {len(deferred_accept)}\n"
            f"sent_miss_count: {len(miss_tags)} / deferred_miss_count: {len(deferred_miss)}\n\n"
            f"## Image Context\n{panorama.get('en', '')}\n\n"
            f"## Accept Tags ({len(accept_tags)}) — ALL pre-verified, compact format\n"
            + "\n".join(
                f"- {t['tag']} [{t.get('category', '?')}] "
                f"({t.get('source_dimension', '?')}, {t.get('confidence', '?')})"
                for t in accept_tags
            ) + "\n"
        )
        if deferred_accept:
            user += (
                f"({len(deferred_accept)} lower-priority tags deferred — "
                f"available via tools if needed)\n"
            )
        user += "\n"
        # Gap 4: pass unknown_tags with explicit "do not include" instruction
        if unknown_tags:
            user += (
                f"## Unresolved Tags ({len(unknown_tags)}) — DO NOT INCLUDE\n"
                + "\n".join(
                    f"- {t.get('tag', '?')}: {t.get('note', 'unresolvable')}"
                    for t in unknown_tags
                ) + "\n"
                + "These tags could not be resolved even after lookup. "
                + "Do NOT include them in the positive prompt. "
                + "If you can verify one via tools, mark it with _rescued: true in note (audit trail only).\n\n"
            )
        if miss_tags:
            user += (
                f"## Missing Concepts ({len(miss_tags)})\n"
                + "\n".join(
                    f"- {m.get('concept', '?')}: {m.get('direction', '')}"
                    f" [{m.get('priority', 'medium')}]"
                    for m in miss_tags
                ) + "\n"
            )
            if deferred_miss:
                user += (
                    f"({len(deferred_miss)} lower-priority miss items deferred)\n"
                )
            user += "\n"
        user += (
            f"## Budget\n"
            f"Positive: {pos_budget[0]}-{pos_budget[1]} words\n"
            f"Negative: {neg_budget[0]}-{neg_budget[1]} words\n\n"
            "Use tools to verify all tags. Output JSON only."
        )

        response = await self.llm_client.chat(
            system, user, llm_config=llm_config,
            tools=mcp_tools,
            tool_executor=lambda name, args: mcp_executor.dispatch(name, args),
        )
        text = response.get("content", "") if isinstance(response, dict) else str(response)
        tool_status = response.get("tool_status", "disabled") if isinstance(response, dict) else "disabled"
        exhausted = response.get("exhausted", False) if isinstance(response, dict) else False
        fallback_used = response.get("fallback_used", False) if isinstance(response, dict) else False

        try:
            text = text.strip()
            if text.startswith("```"):
                text = text.split("\n", 1)[-1].rsplit("```", 1)[0].strip()
            # Use raw_decode to handle multi-JSON responses (GPT models may repeat output)
            decoder = _json.JSONDecoder()
            result, _ = decoder.raw_decode(text)
            # Attach tool status metadata for downstream use
            result["_tool_status"] = tool_status
            result["_exhausted"] = exhausted
            result["_fallback_used"] = fallback_used
            result["_compaction"] = compaction
            # ── Phase 2.5B: prompt trace ──
            result["_prompt_assemble_prompt_trace"] = {
                "system_prompt_name": system_prompt_name,
                "system_prompt_version": system_prompt_version,
                "prompt_tier": prompt_tier,
                "prompt_language": "en",
                "checkpoint_profile_in_prompt": True,
                "profile_context_in_prompt": bool(profile_context_str),
                "profile_token_policy_in_prompt": True if profile_context_str else False,
                "raw_json_prohibition_in_prompt": system_prompt_name != "old_hardcoded",
                "post_processing_notice_in_prompt": system_prompt_name != "old_hardcoded",
            }
            return result
        except (_json.JSONDecodeError, ValueError) as e:
            # ── P1-4.1: Hard guard — NEVER leak raw text as positive ──
            _json_error = str(e)[:200]
            _logger.warning(
                "[prompt_assemble] PromptAssemble JSON parse failed: %s "
                "(exhausted=%s, fallback_used=%s, raw_text_len=%d)",
                _json_error, exhausted, fallback_used, len(text),
            )
            # Sniff: is this a truncated JSON (context exceeded)?
            _is_truncated = (
                exhausted
                or len(text) < 50
                or (text.strip().startswith("{") and not text.strip().endswith("}"))
                or "context exceeded" in text.lower()
            )
            _fail_reason = (
                f"context_exceeded_truncated_json" if _is_truncated
                else f"json_parse_failed: {_json_error}"
            )
            return {
                "positive": "",  # EMPTY — caller MUST use fallback
                "negative": self._default_negative(checkpoint_profile_name),
                "_tool_status": tool_status,
                "_exhausted": exhausted,
                "_fallback_used": fallback_used,
                "_prompt_assemble_parse_failed": True,
                "_parse_fail_reason": _fail_reason,
                "_parse_fail_is_truncated": _is_truncated,
                "_raw_text_head": text[:120],
                "_compaction": compaction,
                # ── Phase 2.5B: prompt trace (even on failure) ──
                "_prompt_assemble_prompt_trace": {
                    "system_prompt_name": system_prompt_name,
                    "system_prompt_version": system_prompt_version,
                    "prompt_tier": prompt_tier,
                    "prompt_language": "en",
                    "checkpoint_profile_in_prompt": True,
                    "profile_context_in_prompt": bool(profile_context_str),
                    "profile_token_policy_in_prompt": True if profile_context_str else False,
                    "raw_json_prohibition_in_prompt": system_prompt_name != "old_hardcoded",
                    "post_processing_notice_in_prompt": system_prompt_name != "old_hardcoded",
                },
            }

    @staticmethod
    def _enforce_human_edits(
        positive: str,
        force_include: list,
        force_exclude: set,
        force_replace: dict,
    ) -> tuple:
        """Post-validate PromptAssemble output against artist hard constraints.

        Returns (corrected_positive, violations_list).
        The artist's edits are the last line of defense — they MUST be respected.
        """
        violations = []
        tags = [t.strip() for t in positive.split(",") if t.strip()]

        # 1. Force-exclude: remove any tag the artist deleted
        filtered = []
        for tag in tags:
            if tag in force_exclude:
                violations.append(f"REMOVED excluded tag: {tag}")
                continue
            filtered.append(tag)
        tags = filtered

        # 2. Force-replace: apply artist-mandated substitutions
        replaced = []
        for tag in tags:
            if tag in force_replace:
                new_tag = force_replace[tag]
                replaced.append(new_tag)
                violations.append(f"REPLACED {tag} → {new_tag}")
            else:
                replaced.append(tag)
        tags = replaced

        # 3. Force-include: append any missing required tags to front
        existing = set(tags)
        for req_tag in force_include:
            if req_tag not in existing:
                tags.insert(0, req_tag)
                violations.append(f"ADDED missing required tag: {req_tag}")

        corrected = ", ".join(tags)
        return corrected, violations

    # ── P1: Subject-count conflict patterns ──

    # Regex for exact count tags: 1girl, 2boys, 3others, 4girls, etc.
    _EXACT_COUNT_RE = re.compile(r"^(\d+)(girl|boy|other)s?$")
    # Known approximate / zero / group count tags
    _APPROXIMATE_COUNT_TAGS = {
        "multiple_girls", "multiple_boys", "multiple_others",
        "solo", "no_humans", "crowd", "group",
    }
    # Chinese number words to int
    _CN_NUM_MAP = {
        "一": 1, "二": 2, "两": 2, "三": 3, "四": 4, "五": 5,
        "六": 6, "七": 7, "八": 8, "九": 9, "十": 10,
        "1": 1, "2": 2, "3": 3, "4": 4, "5": 5,
        "6": 6, "7": 7, "8": 8, "9": 9, "10": 10,
    }
    # English number words to int
    _EN_NUM_MAP = {
        "one": 1, "two": 2, "three": 3, "four": 4, "five": 5,
        "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10,
        "solo": 1, "single": 1,
    }

    @classmethod
    def _resolve_subject_count_conflicts(
        cls, positive_text: str, tag_review: dict,
    ) -> Tuple[str, dict]:
        """Resolve conflicting subject count tags.

        Detects tags like multiple_girls + 4girls + 2others that can't all be true,
        extracts explicit count from intent, and removes contradictory tags.

        Args:
            positive_text: Assembled positive prompt text.
            tag_review: TagReviewIR dict with passthrough.panoramic_narrative.

        Returns:
            (corrected_text, info_dict) where info_dict has:
              - resolved_conflicts: [{removed_tag, kept_tag, reason}]
              - resolved_count_tags: [kept count tags]
              - potential_conflicts: [{tags, note}] when count is ambiguous
        """
        info = {
            "resolved_conflicts": [],
            "resolved_count_tags": [],
            "potential_conflicts": [],
        }

        if not positive_text:
            return positive_text, info

        tokens = [t.strip() for t in positive_text.split(",") if t.strip()]
        if len(tokens) < 2:
            return positive_text, info

        # Normalize tokens for comparison
        from sdxl_assets.glossary.prompt_profiles import normalize_prompt_token
        norm_tokens = {normalize_prompt_token(t).lower(): t for t in tokens}

        # Collect count tags present in output
        exact_counts: dict = {}  # normalized → (number, suffix, raw_token)
        approx_counts: list = []  # [(normalized, raw_token)]
        for norm, raw in norm_tokens.items():
            m = cls._EXACT_COUNT_RE.match(norm)
            if m:
                exact_counts[norm] = (int(m.group(1)), m.group(2), raw)
            elif norm in cls._APPROXIMATE_COUNT_TAGS:
                approx_counts.append((norm, raw))

        if len(exact_counts) + len(approx_counts) < 2:
            return positive_text, info  # No conflict to resolve (need ≥2 count tags)

        # ── Extract intent count ──
        intent_count = cls._extract_intent_count(tag_review)

        # ── Resolve conflicts ──
        removed_tokens: set = set()

        if intent_count is not None and intent_count >= 0:
            # If explicit count, keep matching tags, remove conflicting ones
            if intent_count == 0:
                # no_humans intent → remove all count tags
                for norm, (num, suffix, raw) in exact_counts.items():
                    removed_tokens.add(raw)
                    info["resolved_conflicts"].append({
                        "removed_tag": raw,
                        "kept_tag": "no_humans",
                        "reason": f"intent count={intent_count} conflicts with {norm}",
                    })
                for norm, raw in approx_counts:
                    if norm != "no_humans":
                        removed_tokens.add(raw)
                        info["resolved_conflicts"].append({
                            "removed_tag": raw,
                            "kept_tag": "no_humans",
                            "reason": f"intent count=0 conflicts with {norm}",
                        })

            elif intent_count == 1:
                # solo / 1girl → keep solo/1girl, remove 2+ counts and multiple_*
                for norm, (num, suffix, raw) in exact_counts.items():
                    if num > 1:
                        removed_tokens.add(raw)
                        info["resolved_conflicts"].append({
                            "removed_tag": raw,
                            "kept_tag": info["resolved_count_tags"][0] if info["resolved_count_tags"] else "solo",
                            "reason": f"intent count={intent_count} conflicts with {norm} (num={num})",
                        })
                    else:
                        info["resolved_count_tags"].append(raw)
                for norm, raw in approx_counts:
                    if norm in ("multiple_girls", "multiple_boys", "multiple_others", "crowd", "group"):
                        removed_tokens.add(raw)
                        info["resolved_conflicts"].append({
                            "removed_tag": raw,
                            "kept_tag": "solo",
                            "reason": f"intent count={intent_count} conflicts with {norm}",
                        })
                    elif norm == "solo":
                        info["resolved_count_tags"].append(raw)

            elif intent_count > 1:
                # Multiple subjects → keep 2+/multiple, remove solo/1girl
                for norm, (num, suffix, raw) in exact_counts.items():
                    if num == intent_count:
                        info["resolved_count_tags"].append(raw)
                    elif num != intent_count:
                        removed_tokens.add(raw)
                        info["resolved_conflicts"].append({
                            "removed_tag": raw,
                            "kept_tag": f"{intent_count}{suffix}{'s' if intent_count > 1 else ''}",
                            "reason": f"intent count={intent_count} conflicts with {norm} (num={num})",
                        })
                for norm, raw in approx_counts:
                    if norm == "solo":
                        removed_tokens.add(raw)
                        info["resolved_conflicts"].append({
                            "removed_tag": raw,
                            "reason": f"intent count={intent_count} conflicts with solo",
                        })
                    elif norm in ("multiple_girls", "multiple_boys", "multiple_others"):
                        info["resolved_count_tags"].append(raw)

        else:
            # Ambiguous count — only flag conflicts, don't remove
            # solo + multiple is clearly contradictory
            count_norms = set(exact_counts) | {n for n, _ in approx_counts}
            if "solo" in count_norms and any(
                n in count_norms for n in
                ("multiple_girls", "multiple_boys", "multiple_others", "crowd", "group")
            ):
                info["potential_conflicts"].append({
                    "tags": [raw for _, raw in approx_counts] +
                            [raw for _, _, raw in exact_counts.values()],
                    "note": "solo + multiple count tags detected; intent count unknown",
                })
            # 2+ different exact counts is also suspicious
            distinct_nums = {num for num, _, _ in exact_counts.values()}
            if len(distinct_nums) > 1:
                info["potential_conflicts"].append({
                    "tags": [raw for _, _, raw in exact_counts.values()],
                    "note": f"multiple distinct counts {distinct_nums}; intent count unknown",
                })

        if not removed_tokens:
            return positive_text, info

        # ── Rebuild text without removed tokens ──
        filtered = [t for t in tokens if t not in removed_tokens]
        return ", ".join(filtered), info

    @classmethod
    def _extract_intent_count(cls, tag_review: dict) -> Optional[int]:
        """Extract explicit subject count from intent narrative.

        Scans panoramic_narrative.cn/en and raw_tag_fallback for
        number words (一/二/two/three/solo/单人 etc.).

        Returns:
            int count (0=no_humans, 1=solo, 2+, ...) or None if ambiguous.
        """
        # Collect text sources
        sources = []
        pano_raw = (tag_review.get("passthrough", {}) or {})
        pano = pano_raw.get("panoramic_narrative", {}) or pano_raw.get("director_notes", {}) or {}
        cn = (pano.get("cn", "") or "").strip()
        en = (pano.get("en", "") or "").strip()
        if cn:
            sources.append(("cn", cn))
        if en:
            sources.append(("en", en.lower()))

        # Also check raw_tag_fallback
        raw = (tag_review.get("raw_tag_fallback", "") or "").strip()
        if raw:
            sources.append(("raw", raw))

        # ── Zero-humans detection ──
        zero_patterns = [
            r"(?:没有|无|零)[一-鿿]{0,2}人",
            r"no\s*humans?", r"no\s*people?", r"no\s*characters?",
            r"empty\s*scene", r"landscape\s*only", r"scenery\s*only",
        ]
        for src_type, text in sources:
            for pat in zero_patterns:
                if re.search(pat, text, re.IGNORECASE):
                    return 0

        # ── Solo/single detection ──
        solo_patterns = [
            r"(?:一|单|独|1)\s*(?:个|位|名)?\s*(?:人|女孩?|男孩?|角色|少女)",
            r"solo", r"single\s*(?:girl|boy|person|character)",
            r"one\s*(?:girl|boy|person|character)", r"alone",
            r"(?:单人|一个人|独自)",
        ]
        for src_type, text in sources:
            for pat in solo_patterns:
                if re.search(pat, text, re.IGNORECASE):
                    return 1

        # ── Explicit number detection ──
        # Chinese: 两个女孩, 三个人, 四姐妹
        cn_num_pat = re.compile(
            r"([一二两三四五六七八九十\d]{1,2})\s*(?:个|位|名)?\s*(?:女孩?|男孩?|人|角色|姐妹|兄弟)"
        )
        for src_type, text in sources:
            m = cn_num_pat.search(text)
            if m:
                num_str = m.group(1)
                if num_str in cls._CN_NUM_MAP:
                    return cls._CN_NUM_MAP[num_str]
                try:
                    return int(num_str)
                except ValueError:
                    pass

        # English: two girls, three boys
        en_num_pat = re.compile(
            r"(one|two|three|four|five|six|seven|eight|nine|ten|\d+)\s*(?:girls?|boys?|people|characters?)"
        )
        for src_type, text in sources:
            m = en_num_pat.search(text)
            if m:
                num_str = m.group(1).lower()
                if num_str in cls._EN_NUM_MAP:
                    return cls._EN_NUM_MAP[num_str]
                try:
                    return int(num_str)
                except ValueError:
                    pass

        # ── Crowd/many detection (≥5 as approximate) ──
        crowd_patterns = [
            r"(?:一群|很多|众人|多人|人群)", r"crowd", r"many\s*(?:girls|boys|people)",
            r"group\s*of", r"bunch\s*of",
        ]
        for src_type, text in sources:
            for pat in crowd_patterns:
                if re.search(pat, text, re.IGNORECASE):
                    return None  # Too ambiguous to pin to a number

        return None  # No explicit count found

    @staticmethod
    def _default_negative(checkpoint_profile_name: str = "vanilla_sdxl") -> str:
        try:
            from sdxl_assets.glossary.prompt_profiles import get_default_negative
            return get_default_negative(checkpoint_profile_name)
        except Exception:
            return (
                "low quality, worst quality, blurry, distorted, deformed, "
                "bad anatomy, jpeg artifacts, watermark, text, signature"
            )

    # ═══════════════════════════════════════════════════════════════════════
    # Phase 3: Thin LLM + Deterministic Renderer Pipeline
    # ═══════════════════════════════════════════════════════════════════════

    async def _execute_phase3(
        self, inputs: Dict[str, Any], context: Dict[str, Any]
    ) -> Dict[str, Any]:
        """Phase 3 pipeline: Adapter → Thin LLM → Renderer → Linter → 4-text.

        Architecture (per PROMPTASSEMBLE_PHASE3_IMPLEMENTATION_PLAN.md):
            TagReviewIRV2 → [Adapter] → PromptAssembleInputV2
            → [Thin LLM] → ConceptAssemblyIR
            → [Deterministic Renderer] → 4-text + diagnostics
            → [Phase 3 Linter] → verify → safety_report
        """
        import logging as _logging
        _logger = _logging.getLogger(__name__)

        tag_review = inputs.get("tag_review", {})
        selected_loras = inputs.get("selected_loras", [])
        llm_config_id = inputs.get("llm_config_id", "")
        language = inputs.get("language", "en")
        pos_budget_min = inputs.get("positive_word_budget_min", 120)
        pos_budget_max = inputs.get("positive_word_budget_max", 260)
        checkpoint_profile_name = inputs.get("checkpoint_profile", "vanilla_sdxl")
        human_edits_raw = inputs.get("human_edits") or {}
        enable_post_check = inputs.get("enable_post_check", True)
        override_output = (human_edits_raw.get("override_output") or "").strip() or None

        # ── Extract force_include / force_exclude / force_replace ──
        force_include = [t.strip() for t in human_edits_raw.get("force_include", []) if t and t.strip()]
        force_exclude = set(t.strip() for t in human_edits_raw.get("force_exclude", []) if t and t.strip())
        force_replace = {
            str(k).strip(): str(v).strip()
            for k, v in human_edits_raw.get("force_replace", {}).items()
            if k and v and str(k).strip() and str(v).strip()
        }

        # ── Step 1: Build TagReviewIRV2 from tag_review dict ──
        try:
            from sdxl_assets.glossary.src.tag_review_ir import TagReviewIRV2
            tag_review_v2 = TagReviewIRV2.model_validate(tag_review)
        except Exception as e:
            _logger.warning("[prompt_assemble] TagReviewIRV2 validation failed: %s — using dict passthrough", e)
            # Build a minimal TagReviewIRV2 from dict fields
            tag_review_v2 = self._build_tagreviewir_v2_from_dict(tag_review)

        # ── Step 2: Run adapter: TagReviewIRV2 → PromptAssembleInputV2 ──
        try:
            from sdxl_assets.glossary.src.tagreviewir_to_promptassemble_adapter import (
                TagReviewIRToPromptAssembleAdapter,
            )
            adapter = TagReviewIRToPromptAssembleAdapter()
            # Extract blueprint context from passthrough
            passthrough = tag_review.get("passthrough", {}) if isinstance(tag_review, dict) else {}
            blueprint_ctx = {
                "passthrough": passthrough,
                "dimension_narratives": {
                    "director_notes": passthrough.get("director_notes", {})
                },
            }
            raw_intent = (passthrough.get("panoramic_narrative", {}) or passthrough.get("director_notes", {})).get("cn", "")

            assembly_input = adapter.adapt(
                tag_review_v2,
                blueprint=blueprint_ctx,
                raw_intent=raw_intent,
                checkpoint_profile=checkpoint_profile_name,
                selected_loras=selected_loras,
                force_include=force_include,
                force_exclude=force_exclude,
                force_replace=force_replace,
                override_output=override_output,
                language=language,
                positive_word_budget_min=pos_budget_min,
                positive_word_budget_max=pos_budget_max,
            )
        except Exception as e:
            _logger.error("[prompt_assemble] Adapter failed: %s", e)
            return self._fallback_output(
                tag_review.get("raw_tag_fallback", ""),
                f"Phase 3 adapter failed: {e}",
                exclude_from_ab_normal=True,
                checkpoint_profile_name=checkpoint_profile_name,
            )

        # ── Step 3: Load LLM config ──
        try:
            llm_config = self.llm_client.get_llm_config_from_db(llm_config_id)
        except Exception as e:
            return self._fallback_output(
                tag_review.get("raw_tag_fallback", ""),
                f"LLM config load failed: {e}",
                checkpoint_profile_name=checkpoint_profile_name,
            )

        # ── Step 4: Build thin LLM prompt ──
        try:
            from .core.skill_loader import SkillLoader
            loader = SkillLoader()
            model = (llm_config.get("model") or llm_config.get("model_name") or "").lower()
            provider = (llm_config.get("provider") or "").lower()
            lite_markers = {"mini", "haiku", "flash", "8b", "7b", "lite"}
            if any(m in model for m in lite_markers) or provider in ("local", "ollama", "llama"):
                tier = "lite"
            else:
                tier = "strong"

            system = loader.load_skill("prompt_assemble", "en", tier=tier)
            if not system:
                system = self._phase3_fallback_system_prompt()
                _logger.warning("[prompt_assemble] Phase 3 skill not found, using fallback system prompt")
        except Exception as e:
            system = self._phase3_fallback_system_prompt()
            _logger.warning("[prompt_assemble] SkillLoader failed: %s", e)

        # ── Build user prompt with all six input channels ──
        user_prompt = self._build_phase3_user_prompt(assembly_input)

        # ── Step 5: Split-call thin LLM (NODE5_CARRYOVER_FIX_COMMAND.md) ──
        # Call 1: accepted_tags → canonical ConceptUnits
        # Call 2: creative_carryover → descriptive ConceptUnits
        # 拆为两次独立 LLM 调用，治 8B 顾此失彼
        from sdxl_assets.glossary.src.prompt_assembly_ir import (
            ConceptAssemblyIR, ConceptUnit, ConceptAssemblyDiagnostics,
        )

        _logger.info("[prompt_assemble] Phase 3 split-call: tier=%s, accepted=%d, carryover=%d",
                     tier, len(assembly_input.accepted_tags),
                     len(assembly_input.creative_carryover))

        base_ir = None
        carryover_llm_units = []
        carryover_fallback_units = []

        # ── Call 1: accepted_tags → canonical ConceptUnits ──
        user_call1 = self._strip_carryover_section(user_prompt)
        _logger.info("[prompt_assemble] Call 1: accepted_tags (%d) → canonical units",
                     len(assembly_input.accepted_tags))

        try:
            resp1 = await self.llm_client.chat(
                system, user_call1, llm_config=llm_config,
                tools=None, tool_executor=None,
            )
            raw1 = resp1.get("content", "") if isinstance(resp1, dict) else str(resp1)
            raw1 = raw1.strip()
            if raw1.startswith("```"):
                raw1 = raw1.split("\n", 1)[-1].rsplit("```", 1)[0].strip()
            decoder = _json.JSONDecoder()
            data1, _ = decoder.raw_decode(raw1)
            base_ir = ConceptAssemblyIR.model_validate(data1)
        except Exception as e:
            _logger.warning("[prompt_assemble] Call 1 failed: %s — using deterministic fallback", e)
            base_ir = self._build_minimal_concept_ir(assembly_input)

        # ── Call 2: creative_carryover → descriptive ConceptUnits ──
        carryover_items = [
            cc for cc in assembly_input.creative_carryover
            if cc.get("allowed_for_prompt_assemble", True)
        ]
        if carryover_items:
            _logger.info("[prompt_assemble] Call 2: creative_carryover (%d items) → descriptive units",
                         len(carryover_items))

            carryover_system = self._load_carryover_skill("lite")
            if not carryover_system:
                carryover_system = self._load_carryover_skill("strong") or system

            carryover_user = self._build_carryover_user_prompt(assembly_input)

            try:
                resp2 = await self.llm_client.chat(
                    carryover_system, carryover_user, llm_config=llm_config,
                    tools=None, tool_executor=None,
                )
                raw2 = resp2.get("content", "") if isinstance(resp2, dict) else str(resp2)
                raw2 = raw2.strip()
                if raw2.startswith("```"):
                    raw2 = raw2.split("\n", 1)[-1].rsplit("```", 1)[0].strip()

                # ── Dimension soft-repair: fix illegal dims from Call 2 LLM ──
                _dim_lookup = {}
                for cc in carryover_items:
                    cid = cc.get("source_concept_id", "")
                    dim = cc.get("dimension", "")
                    if cid and dim in _LEGAL_DIMS:
                        _dim_lookup[cid] = dim

                data2, _ = decoder.raw_decode(raw2)
                raw_call2_units = data2.get("concept_units", [])
                for cu_dict in raw_call2_units:
                    dim = cu_dict.get("dimension", "")
                    if dim not in _LEGAL_DIMS:
                        sref = cu_dict.get("source_ref", "")
                        if sref.startswith("carryover:"):
                            cid = sref[len("carryover:"):]
                            ref_dim = _dim_lookup.get(cid, "")
                            if ref_dim in _LEGAL_DIMS:
                                cu_dict["dimension"] = ref_dim
                                cu_dict["notes"] = (
                                    (cu_dict.get("notes", "") or "")
                                    + f" [dimension:soft_repaired from={dim} to={ref_dim} via source_ref]"
                                ).strip()
                    try:
                        carryover_llm_units.append(ConceptUnit.model_validate(cu_dict))
                    except Exception:
                        pass
            except Exception as e:
                _logger.warning("[prompt_assemble] Call 2 failed: %s", e)

            # ── Deterministic fallback: inject carryover items LLM missed ──
            carried_source_refs = set()
            for cu in carryover_llm_units:
                sref = getattr(cu, "source_ref", "")
                carried_source_refs.add(sref)

            carryover_fallback_units = self._build_carryover_fallback_units(
                carryover_items, carried_source_refs, fb_start_idx=0,
            )
            if carryover_fallback_units:
                _logger.warning("[prompt_assemble] Carryover fallback: injected %d missed items",
                               len(carryover_fallback_units))

        # ── Merge: base units + carryover LLM units + fallback units ──
        all_units = list(base_ir.concept_units) if base_ir else []
        all_units.extend(carryover_llm_units)
        all_units.extend(carryover_fallback_units)

        for i, u in enumerate(all_units):
            u.unit_id = f"cu_{i+1:03d}"

        _cc_llm = len(carryover_llm_units)
        _cc_fb = len(carryover_fallback_units)
        _base_count = len(base_ir.concept_units) if base_ir else 0

        _final_diag = ConceptAssemblyDiagnostics(
            total_concept_units=len(all_units),
            accepted_tag_units=_base_count,
            creative_carryover_units=_cc_llm + _cc_fb,
            miss_fallback_units=base_ir.diagnostics.miss_fallback_units if (base_ir and base_ir.diagnostics) else 0,
            blueprint_units=base_ir.diagnostics.blueprint_units if (base_ir and base_ir.diagnostics) else 0,
            profile_units=base_ir.diagnostics.profile_units if (base_ir and base_ir.diagnostics) else 0,
            unresolved_count=base_ir.diagnostics.unresolved_count if (base_ir and base_ir.diagnostics) else 0,
            warning_count=base_ir.diagnostics.warning_count if (base_ir and base_ir.diagnostics) else 0,
            forbidden_leakage_detected=base_ir.diagnostics.forbidden_leakage_detected if (base_ir and base_ir.diagnostics) else False,
            forbidden_leakage_details=base_ir.diagnostics.forbidden_leakage_details if (base_ir and base_ir.diagnostics) else [],
        )

        assembly_ir = ConceptAssemblyIR(
            meta={
                "producer_node": "prompt_assemble_thin_llm_split",
                "version": "3.0.0",
                "checkpoint_profile": checkpoint_profile_name,
                "call1_units": _base_count,
                "call2_llm_carryover_units": _cc_llm,
                "call2_fallback_carryover_units": _cc_fb,
            },
            concept_units=all_units,
            unresolved_concepts=base_ir.unresolved_concepts if base_ir else [],
            assembly_warnings=base_ir.assembly_warnings if base_ir else [],
            diagnostics=_final_diag,
        )

        # ── Step 7: Deterministic renderer ──
        try:
            from .renderer import render_prompts

            # Convert LoraSpec objects to dicts for renderer
            lora_dicts = []
            for lora in assembly_input.selected_loras:
                if hasattr(lora, 'model_dump'):
                    lora_dicts.append(lora.model_dump())
                elif isinstance(lora, dict):
                    lora_dicts.append(lora)
                else:
                    lora_dicts.append({
                        "primary_trigger": getattr(lora, "primary_trigger", ""),
                        "alternative_triggers": getattr(lora, "alternative_triggers", []),
                        "trigger_placement": getattr(lora, "trigger_placement", "both"),
                        "trigger_mode": getattr(lora, "trigger_mode", "explicit"),
                        "semantic_role": getattr(lora, "semantic_role", "style"),
                        "weight": getattr(lora, "weight", 1.0),
                    })

            render_output = render_prompts(
                assembly_ir,
                checkpoint_profile=checkpoint_profile_name,
                selected_loras=lora_dicts,
                force_include=force_include,
                force_exclude=force_exclude,
                force_replace=force_replace,
                override_output=override_output,
                positive_word_budget_max=pos_budget_max,
            )
        except Exception as e:
            _logger.error("[prompt_assemble] Renderer failed: %s", e)
            return self._fallback_output(
                tag_review.get("raw_tag_fallback", ""),
                f"Phase 3 renderer failed: {e}",
                exclude_from_ab_normal=True,
                checkpoint_profile_name=checkpoint_profile_name,
            )

        # ── Step 8: Phase 3 linter ──
        if enable_post_check:
            try:
                from .phase3_linter import lint_render_output
                lint_report = lint_render_output(render_output, assembly_input)
                if not lint_report.passed:
                    _logger.warning("[prompt_assemble] Phase 3 linter: %d violations, %d warnings",
                                   len(lint_report.violations), len(lint_report.warnings))
                    for v in lint_report.violations:
                        _logger.warning("[prompt_assemble] LINT VIOLATION [%s]: %s", v.rule, v.message)
                    # Merge linter findings into safety report
                    render_output.safety_report.status = "linter_fail" if lint_report.violations else render_output.safety_report.status
                    if lint_report.exclude_from_ab_normal_pool:
                        render_output.safety_report.exclude_from_ab_normal_pool = True
                        if "phase3_linter_violations" not in render_output.safety_report.exclude_reasons:
                            render_output.safety_report.exclude_reasons.append("phase3_linter_violations")
            except Exception as e:
                _logger.warning("[prompt_assemble] Phase 3 linter failed: %s", e)

        # ── Step 10: Profile-aware negative merge for Phase 3 output ──
        try:
            from sdxl_assets.glossary.prompt_profiles import merge_negative_prompt
            neg_g, neg_trace = merge_negative_prompt(
                checkpoint_profile_name,
                llm_negative="",  # Phase 3: no LLM negative
                force_exclude_set=force_exclude if force_exclude else None,
            )
            render_output.negative_text_g = neg_g
            render_output.negative_text_l = neg_g
        except Exception as e:
            _logger.warning("[prompt_assemble] Phase 3 negative merge failed: %s", e)

        # ── Phase 1 Task 1.0: profile_selection_mode tracking ──
        _profile_selection_mode = "unknown_or_default"
        _profile_selection_warning = False
        if checkpoint_profile_name in ("pony_v6", "illustrious_noobai"):
            _profile_selection_mode = "manual"
        else:
            _profile_selection_warning = True

        _logger.info(
            "[prompt_assemble] Phase 3 complete: pos_g=%d chars pos_l=%d chars neg=%d chars status=%s",
            len(render_output.positive_text_g), len(render_output.positive_text_l),
            len(render_output.negative_text_g),
            render_output.safety_report.status if render_output.safety_report else "unknown",
        )

        return {
            "positive_text_g": render_output.positive_text_g,
            "positive_text_l": render_output.positive_text_l,
            "negative_text_g": render_output.negative_text_g,
            "negative_text_l": render_output.negative_text_l,
            "safety_report": {
                "source": "PromptAssemblePhase3",
                "status": render_output.safety_report.status if render_output.safety_report else "ok",
                "checkpoint_profile": checkpoint_profile_name,
                "profile_selection_mode": _profile_selection_mode,
                "profile_selection_warning": _profile_selection_warning,
                "accepted_tags_preserved": render_output.safety_report.accepted_tags_preserved if render_output.safety_report else 0,
                "creative_carryover_consumed": render_output.safety_report.creative_carryover_consumed if render_output.safety_report else 0,
                "dropped_inferred_blocked": render_output.safety_report.dropped_inferred_blocked if render_output.safety_report else 0,
                "rejected_tags_blocked": render_output.safety_report.rejected_tags_blocked if render_output.safety_report else 0,
                "lora_triggers_present": render_output.safety_report.lora_triggers_present if render_output.safety_report else 0,
                "lora_triggers_missing": render_output.safety_report.lora_triggers_missing if render_output.safety_report else 0,
                "exclude_from_ab_normal_pool": render_output.safety_report.exclude_from_ab_normal_pool if render_output.safety_report else False,
                "exclude_reasons": render_output.safety_report.exclude_reasons if render_output.safety_report else [],
                "message": render_output.safety_report.message if render_output.safety_report else "",
                "hits": [],
                "action": "allow",
                "canonical_blocks": render_output.safety_report.canonical_blocks_removed if render_output.safety_report else [],
                "destructive_removed_tokens": [],
                "renderer_diagnostics": render_output.renderer_diagnostics.model_dump() if render_output.renderer_diagnostics else {},
                "provenance_trace_entries": len(render_output.provenance_trace.entries) if render_output.provenance_trace else 0,
            },
        }

    # ═══════════════════════════════════════════════════
    # Carryover split-call helpers (NODE5_CARRYOVER_FIX_COMMAND.md)
    # ═══════════════════════════════════════════════════

    @staticmethod
    def _load_carryover_skill(tier: str = "lite") -> Optional[str]:
        """Load the carryover translate system prompt from its formal skill file."""
        skill_name = "prompt_assemble_carryover_translate"
        filename = f"{skill_name}.lite.en.md" if tier == "lite" else f"{skill_name}.en.md"
        skill_dir = Path(__file__).parent / "skills"
        for path in [skill_dir / filename, skill_dir / f"{skill_name}.en.md"]:
            if path.exists():
                return path.read_text(encoding="utf-8")
        return None

    @staticmethod
    def _strip_carryover_section(user_prompt: str) -> str:
        """Strip the creative_carryover section from the user prompt for Call 1."""
        marker = "\n## creative_carryover"
        if marker not in user_prompt:
            return user_prompt
        before = user_prompt.split(marker, 1)[0]
        after_marker = user_prompt.split(marker, 1)[1]
        next_section = after_marker.find("\n## ")
        if next_section >= 0:
            after = after_marker[next_section:]
        else:
            after = ""
        return before + after

    def _build_carryover_user_prompt(self, assembly_input) -> str:
        """Build a focused user prompt for Call 2: only creative_carryover items."""
        parts = []
        parts.append(f"checkpoint_profile: {assembly_input.checkpoint_profile}")
        parts.append("")
        parts.append(f"Translate these {len(assembly_input.creative_carryover)} "
                     f"creative_carryover items to SDXL-compatible descriptive ConceptUnits:")
        parts.append("")
        for i, cc in enumerate(assembly_input.creative_carryover):
            if not cc.get("allowed_for_prompt_assemble", True):
                continue
            text = cc.get("concept_en") or cc.get("concept_cn", "?")
            ctype = cc.get("carryover_type", "art_direction")
            strength = cc.get("strength", "medium")
            dim = cc.get("dimension", "style")
            cid = cc.get("source_concept_id", "")
            parts.append(f"{i+1}. [{ctype}] {text}  (strength={strength}, dim={dim}, ref={cid})")
        parts.append("")
        parts.append("Output ConceptAssemblyIR JSON only. Every item MUST have at least 1 unit.")
        return "\n".join(parts)

    def _build_carryover_fallback_units(
        self, carryover_items: list, carried_source_refs: set, fb_start_idx: int = 0,
    ) -> list:
        """Build deterministic fallback ConceptUnits for carryover items the LLM missed."""
        from sdxl_assets.glossary.src.prompt_assembly_ir import ConceptUnit

        fallback_units = []
        for cc in carryover_items:
            cc_cid = cc.get("source_concept_id", "")
            cc_cn = cc.get("concept_cn", "")
            cc_en = cc.get("concept_en", "")

            # Check if already carried by LLM
            cc_ref_cid = f"carryover:{cc_cid}" if cc_cid else ""
            cc_ref_cn = f"carryover:{cc_cn}" if cc_cn else ""
            cc_ref_en = f"carryover:{cc_en}" if cc_en else ""
            if ((cc_ref_cid and cc_ref_cid in carried_source_refs) or
                (cc_ref_cn and cc_ref_cn in carried_source_refs) or
                (cc_ref_en and cc_ref_en in carried_source_refs)):
                continue

            # Build deterministic fallback unit
            text = cc_en or cc_cn or ""
            ctype = cc.get("carryover_type", "art_direction")
            strength = cc.get("strength", "medium")
            unit_type = _CARRYOVER_TYPE_TO_UNIT_TYPE.get(ctype, "descriptive_modifier")
            block = _CARRYOVER_TYPE_TO_BLOCK.get(ctype, "style")
            dim = cc.get("dimension", "style")
            idx = fb_start_idx + len(fallback_units)
            fb_source_ref = (
                f"carryover:{cc_cid}" if cc_cid
                else (f"carryover:{cc_cn}" if cc_cn else f"carryover:fb_{idx:03d}")
            )
            try:
                fb_unit = ConceptUnit(
                    unit_id=f"cu_fb_{idx:03d}",
                    source="creative_carryover",
                    source_ref=fb_source_ref,
                    text=text if isinstance(text, str) else str(text),
                    unit_type=unit_type,
                    dimension=dim if dim in _LEGAL_DIMS else "style",
                    block=block,
                    importance=_STRENGTH_IMPORTANCE.get(strength, "supporting"),
                    salience=_STRENGTH_SALIENCE.get(strength, 100),
                    canonical=False,
                    allow_text_l=(unit_type in ("pose_direction", "expression_direction", "object_phrase")),
                    allow_text_g=(unit_type not in ("pose_direction", "expression_direction", "object_phrase")),
                    must_keep=False,
                    forbidden_conflicts=[],
                    reason=(
                        f"CARRYOVER_FALLBACK_RAW: untranslated carryover — "
                        f"deterministic injection (LLM did not produce this item). "
                        f"strength={strength}, type={ctype}"
                    ),
                )
                fallback_units.append(fb_unit)
            except Exception:
                pass  # skip malformed carryover items
        return fallback_units

    def _build_phase3_user_prompt(self, assembly_input) -> str:
        """Build the user prompt for the Phase 3 thin LLM with all six input channels."""
        from sdxl_assets.glossary.src.prompt_assembly_ir import PromptAssembleInputV2

        parts = []

        # ── checkpoint_profile ──
        parts.append(f"## checkpoint_profile: {assembly_input.checkpoint_profile}")

        # ── director_notes (if available) ──
        dn = assembly_input.director_notes
        if dn and any(dn.values()):
            parts.append("## director_notes")
            if dn.get("visual_premise"):
                parts.append(f"visual_premise: {dn['visual_premise']}")
            if dn.get("emotional_thesis"):
                parts.append(f"emotional_thesis: {dn['emotional_thesis']}")
            if dn.get("tension"):
                parts.append(f"tension: {dn['tension']}")
            if dn.get("restraint"):
                parts.append(f"restraint: {dn['restraint']}")

        # ── raw_intent (if available) ──
        if assembly_input.raw_intent:
            parts.append(f"## raw_intent\n{assembly_input.raw_intent}")

        # ── accepted_tags ──
        parts.append(f"## accepted_tags ({len(assembly_input.accepted_tags)})")
        for t in assembly_input.accepted_tags:
            tag = t.get("tag", "?")
            dim = t.get("dimension", "?")
            conf = t.get("confidence", "medium")
            covers = t.get("covers_concept_ids", [])
            parts.append(f"- {tag} [dim={dim}, conf={conf}] covers={covers}")

        # ── creative_carryover ──
        cc_list = assembly_input.creative_carryover
        if cc_list:
            parts.append(f"\n## creative_carryover ({len(cc_list)})")
            for cc in cc_list:
                if not cc.get("allowed_for_prompt_assemble", True):
                    continue
                text = cc.get("concept_en") or cc.get("concept_cn", "?")
                ctype = cc.get("carryover_type", "art_direction")
                strength = cc.get("strength", "medium")
                parts.append(f"- {text} [type={ctype}, strength={strength}]")

        # ── dropped_inferred_details (FORBIDDEN) ──
        dd_list = assembly_input.dropped_inferred_details
        if dd_list:
            parts.append(f"\n## dropped_inferred_details — FORBIDDEN ({len(dd_list)})")
            for dd in dd_list:
                text = dd.get("concept_en") or dd.get("concept_cn", "?")
                reason = dd.get("reason_type", "unspecified")
                parts.append(f"- FORBIDDEN: {text} (reason={reason})")

        # ── rejected_tags (FORBIDDEN) ──
        rt_list = assembly_input.rejected_tags
        if rt_list:
            parts.append(f"\n## rejected_tags — FORBIDDEN ({len(rt_list)})")
            for rt in rt_list:
                tag = rt.get("tag", "?")
                reason = rt.get("reason_type", rt.get("reason", "semantic_mismatch"))
                parts.append(f"- FORBIDDEN: {tag} (reason={reason})")

        # ── miss_tags ──
        mt_list = assembly_input.miss_tags
        if mt_list:
            parts.append(f"\n## miss_tags ({len(mt_list)})")
            for mt in mt_list:
                concept = mt.get("concept_en") or mt.get("concept_cn", "?")
                direction = mt.get("direction", "")
                dim = mt.get("dimension", "?")
                parts.append(f"- {concept} [dim={dim}] direction: {direction}")

        # ── uncertain_tags ──
        ut_list = assembly_input.uncertain_tags
        if ut_list:
            parts.append(f"\n## uncertain_tags — DIAGNOSTIC ONLY ({len(ut_list)})")
            for ut in ut_list:
                tag = ut.get("tag_or_concept", "?")
                parts.append(f"- IGNORE: {tag}")

        # ── coverage_audit summary ──
        ca_list = assembly_input.coverage_audit
        if ca_list:
            must_cover = [ca for ca in ca_list if ca.get("must_cover")]
            if must_cover:
                parts.append(f"\n## coverage_audit must_cover ({len(must_cover)})")
                for ca in must_cover:
                    parts.append(f"- {ca.get('concept_id', '?')}: {ca.get('text_cn', '?')} "
                               f"[source={ca.get('source', '?')}, status={ca.get('status', '?')}]")

        # ── human constraints ──
        if assembly_input.force_include:
            parts.append(f"\n## force_include (MUST include): {', '.join(assembly_input.force_include)}")
        if assembly_input.force_exclude:
            parts.append(f"## force_exclude (MUST NOT include): {', '.join(assembly_input.force_exclude)}")
        if assembly_input.force_replace:
            repl = ", ".join(f"{k}→{v}" for k, v in assembly_input.force_replace.items())
            parts.append(f"## force_replace: {repl}")

        # ── Budget ──
        parts.append(f"\n## Budget\nPositive: {assembly_input.positive_word_budget_min}-{assembly_input.positive_word_budget_max} words")

        return "\n".join(parts)

    @staticmethod
    def _phase3_fallback_system_prompt() -> str:
        """Minimal fallback system prompt for Phase 3 thin LLM."""
        return (
            "You are LLM-2 / PromptAssemble. Output ConceptAssemblyIR JSON only.\n"
            "Map accepted_tags → canonical_tag ConceptUnit.\n"
            "Map creative_carryover → descriptive ConceptUnit (canonical=false).\n"
            "dropped_inferred_details and rejected_tags are FORBIDDEN — no ConceptUnit.\n"
            "miss_tags → natural-language ConceptUnit or unresolved_concepts.\n"
            "Do NOT write final prompt strings. Do NOT invent canonical tags.\n"
            "Output valid JSON only, no markdown."
        )

    def _build_tagreviewir_v2_from_dict(self, tag_review: dict):
        """Build a minimal TagReviewIRV2 from a tag_review dict when pydantic validation fails."""
        from sdxl_assets.glossary.src.tag_review_ir import TagReviewIRV2
        # Try to construct from available fields
        try:
            return TagReviewIRV2(
                accepted_tags=tag_review.get("accepted_tags", []),
                rejected_tags=tag_review.get("rejected_tags", []),
                miss_tags=tag_review.get("miss_tags", []),
                creative_carryover=tag_review.get("creative_carryover", []),
                dropped_inferred_details=tag_review.get("dropped_inferred_details", []),
                uncertain_tags=tag_review.get("uncertain_tags", []),
                coverage_audit=tag_review.get("coverage_audit", []),
            )
        except Exception:
            # Last resort: empty TagReviewIRV2
            return TagReviewIRV2()

    @staticmethod
    def _build_minimal_concept_ir(assembly_input) -> "ConceptAssemblyIR":
        """Build a minimal ConceptAssemblyIR from accepted_tags when thin LLM fails.

        This is a deterministic fallback — every accepted_tag becomes a canonical_tag unit.
        """
        from sdxl_assets.glossary.src.prompt_assembly_ir import (
            ConceptAssemblyIR, ConceptUnit, ConceptAssemblyDiagnostics,
        )

        units = []
        for i, tag in enumerate(assembly_input.accepted_tags):
            tag_name = tag.get("tag", "")
            if not tag_name:
                continue
            units.append(ConceptUnit(
                unit_id=f"cu_fb_{i:03d}",
                source="accepted_tag",
                source_ref=f"tag:{tag_name}",
                text=tag_name,
                unit_type="canonical_tag",
                dimension=tag.get("dimension", "character"),
                block=_dim_to_block(tag.get("dimension", "")),
                importance="supporting",
                salience=100,
                canonical=True,
                allow_text_l=True,
                allow_text_g=True,
                must_keep=False,
                reason="deterministic fallback from accepted_tag",
            ))

        return ConceptAssemblyIR(
            meta={"producer_node": "prompt_assemble_fallback", "version": "3.0.0"},
            concept_units=units,
            diagnostics=ConceptAssemblyDiagnostics(
                total_concept_units=len(units),
                accepted_tag_units=len(units),
            ),
        )

    def _fallback_output(self, fallback_text: str, reason: str,
                         exclude_from_ab_normal: bool = False,
                         checkpoint_profile_name: str = "vanilla_sdxl",
                         prompt_assemble_input_compaction: dict = None) -> Dict[str, Any]:
        """Build fallback output when PromptAssemble assembly cannot proceed.

        exclude_from_ab_normal: if True, this output should NOT be counted as
        a normal A-arm sample in A/B testing (§6). The fallback bypasses PromptAssemble
        and uses raw retriever output, which is not representative of the
        full pipeline's intended quality.
        """
        import logging as _logging
        _logger = _logging.getLogger(__name__)

        positive = fallback_text
        negative = self._default_negative(checkpoint_profile_name)
        renderer_trace = {"fallback_renderer_used": False}
        negative_trace = {"fallback_negative_merge_used": False}

        # ── P0 fix: try profile-aware rendering even in fallback path ──
        # This ensures auto_inject tokens are present and block ordering is applied,
        # even when PromptAssemble failed. Without this, a pony_v6 fallback would lack
        # score_9/score_8_up/etc. and produce degraded image quality.
        if fallback_text.strip():
            try:
                from sdxl_assets.glossary.prompt_profiles import (
                    render_ordered_prompt, merge_negative_prompt,
                )
                positive, renderer_trace = render_ordered_prompt(
                    fallback_text,
                    checkpoint_profile_name,
                    force_include_set=set(),
                    override_output_active=False,
                    user_supplied_profile_set=set(),
                )
                renderer_trace["fallback_renderer_used"] = True
            except Exception as e:
                _logger.warning("[prompt_assemble] fallback renderer failed: %s", e)
                renderer_trace = {"fallback_renderer_used": False, "error": str(e)}

            try:
                negative, negative_trace = merge_negative_prompt(
                    checkpoint_profile_name,
                    llm_negative=negative,
                )
                negative_trace["fallback_negative_merge_used"] = True
            except Exception as e:
                _logger.warning("[prompt_assemble] fallback negative merge failed: %s", e)
                negative_trace = {"fallback_negative_merge_used": False, "error": str(e)}

        # ── Phase 1 Task 1.0: profile_selection_mode in fallback ──
        _fallback_selection_mode = "unknown_or_default"
        _fallback_selection_warning = False
        if checkpoint_profile_name in ("pony_v6", "illustrious_noobai"):
            _fallback_selection_mode = "manual"
        else:
            _fallback_selection_warning = True

        return {
            "positive_text_g": positive,
            "positive_text_l": positive,
            "negative_text_g": negative,
            "negative_text_l": negative,
            "safety_report": {
                "source": "PromptAssemble",
                "status": "llm_fallback",
                "checkpoint_profile": checkpoint_profile_name,
                # Phase 1 Task 1.0
                "profile_selection_mode": _fallback_selection_mode,
                "profile_selection_warning": _fallback_selection_warning,
                # Legacy fallback fields
                "hits": [],
                "action": "allow",
                "message": reason,
                "exclude_from_ab_normal_pool": exclude_from_ab_normal,
                "renderer_trace": renderer_trace,
                "negative_trace": negative_trace,
                "prompt_assemble_input_compaction": prompt_assemble_input_compaction or {},
            },
        }


if __name__ == "__main__":
    import asyncio, json, argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("--json", type=str, help="JSON input")
    args = parser.parse_args()
    if args.json:
        inputs = json.loads(args.json)
        plugin = PromptAssemblePlugin()
        result = asyncio.run(plugin.execute(inputs, {}))
        print(json.dumps(result, ensure_ascii=False, indent=2))
