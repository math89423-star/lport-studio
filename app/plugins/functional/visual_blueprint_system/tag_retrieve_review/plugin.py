"""TagRetrieveReview (TagReviewIR) — 召回 + 分类标注，只判定不修改。

SDXL_Translator_Rearchitecture_Plan.md §2.3 节点一。
职责锁死: 输出 schema 中没有任何"修改"字段。
miss_tags 只给 concept + suggested_direction，不给 canonical tag。
"""

from pydantic import BaseModel, Field
from typing import Dict, Any, List
import sys
from pathlib import Path

plugins_path = Path(__file__).parent.parent.parent.parent
if str(plugins_path) not in sys.path:
    sys.path.insert(0, str(plugins_path))

from base import PluginBase, PluginMetadata, PluginParameterConfig


class RetrieveReviewInput(BaseModel):
    """TagReviewIR 输入 — VisualBlueprintIR + 召回参数"""
    visual_blueprint: Dict[str, Any] = Field(
        description="SlimBlueprintIR v2.0 (meta + dimension_narratives + key_concepts)",
        json_schema_extra={"portType": "json"},
    )
    llm_config_id: str = Field(
        default="",
        description="LLM 配置（可选，空字符串表示自动选择）",
        json_schema_extra={"portType": "enum", "options": []},
    )
    per_dimension_k: int = Field(
        default=8,
        description="每维度最大召回候选数",
        json_schema_extra={"portType": "int"},
    )
    vector_threshold: float = Field(
        default=0.65,
        description="向量召回最低相似度阈值",
        json_schema_extra={"portType": "float"},
    )
    panoramic_low_conf_k: int = Field(
        default=5,
        description="全景叙事补漏最大候选数",
        json_schema_extra={"portType": "int"},
    )
    enable_llm_review: bool = Field(
        default=True,
        description="启用 TagReviewIR 审阅分类（关闭时仅输出原始召回结果）",
        json_schema_extra={"portType": "boolean"},
    )


class RetrieveReviewOutput(BaseModel):
    """TagReviewIR 输出 — TagReviewIR 结构化的 tag 分类"""
    tag_review: Dict[str, Any] = Field(
        default_factory=dict,
        description="TagReviewIR — accept/wrong/unknown/miss 四象限 + passthrough + raw_tag_fallback",
        json_schema_extra={"portType": "json"},
    )


class TagRetrieveReviewPlugin(PluginBase):
    """节点一：TagRetrieveReview (TagReviewIR)

    Pipeline:
      1. 从 VisualBlueprintIR 分维召回 (§3 search_from_blueprint)
      2. 否定层正负分组 (§4)
      3. TagReviewIR 对召回候选分类: accept / wrong / unknown / miss
      4. 输出 TagReviewIR → 节点二 PromptAssemble
    """

    @property
    def metadata(self) -> PluginMetadata:
        return PluginMetadata(
            name="tag_retrieve_review",
            display_name="标签检索与审查",
            version="2.0.0",
            author="L-Port Team",
            description="分维度召回标签并做 LLM 分类审查，输出标签审查 IR。",
            tags=["蓝图", "检索", "SDXL", "VB", "VB_标签"],
            category="plugin",
            role="process",
        )

    def get_input_schema(self) -> type[BaseModel]:
        return RetrieveReviewInput

    def get_output_schema(self) -> type[BaseModel]:
        return RetrieveReviewOutput

    def get_parameter_config(self) -> Dict[str, PluginParameterConfig]:
        return {
            "visual_blueprint": PluginParameterConfig(pinnable=True, importance=10, default_pinned=True),
            "llm_config_id": PluginParameterConfig(pinnable=True, importance=9, default_pinned=False),
            "per_dimension_k": PluginParameterConfig(pinnable=True, importance=3, default_pinned=False, advanced=True),
            "vector_threshold": PluginParameterConfig(pinnable=True, importance=3, default_pinned=False, advanced=True),
            "panoramic_low_conf_k": PluginParameterConfig(pinnable=True, importance=3, default_pinned=False, advanced=True),
            "enable_llm_review": PluginParameterConfig(pinnable=True, importance=5, default_pinned=False),
        }

    async def execute(self, inputs: Dict[str, Any], context: Dict[str, Any]) -> Dict[str, Any]:
        """执行分维召回 + TagReviewIR 分类标注。"""
        import logging as _logging
        _logger = _logging.getLogger(__name__)

        visual_blueprint = inputs.get("visual_blueprint", {})
        llm_config_id = inputs.get("llm_config_id", "")
        per_dimension_k = inputs.get("per_dimension_k", 8)
        vector_threshold = inputs.get("vector_threshold", 0.65)
        panoramic_low_conf_k = inputs.get("panoramic_low_conf_k", 5)
        enable_llm_review = inputs.get("enable_llm_review", True)

        if not visual_blueprint:
            return {"tag_review": self._empty_review("visual_blueprint 为空", "empty_blueprint")}

        # ── Step 1: Dimension-aware recall ──
        try:
            from sdxl_assets.glossary.src.retriever import ExactRetriever
            from sdxl_assets.glossary.src.vector_retriever import VectorRetriever
            from sdxl_assets.glossary.src.decomposed_retriever import DecomposedHybridRetriever

            exact = ExactRetriever()
            vector = VectorRetriever()
            retriever = DecomposedHybridRetriever(exact, vector)

            recall_result = retriever.search_from_blueprint(
                visual_blueprint,
                per_dimension_k=per_dimension_k,
                vector_threshold=vector_threshold,
                panoramic_low_conf_k=panoramic_low_conf_k,
            )
        except Exception as e:
            _logger.error("[tag_retrieve_review] 分维召回失败: %s", e)
            return {"tag_review": self._empty_review(f"分维召回失败: {e}", "retriever_failed")}

        # ── Step 2: Polarity grouping from negation layer ──
        merged = recall_result.get("merged", {})
        all_tags = (
            merged.get("high_confidence", []) +
            merged.get("medium_confidence", []) +
            merged.get("low_confidence", [])
        )

        accept_tags = []
        wrong_tags = []
        unknown_tags = []
        miss_tags = []
        for t in all_tags:
            polarity = t.get("_unit_polarity", "positive")
            tag_info = {
                "tag": t.get("en", ""),
                "zh_gloss": t.get("zh_gloss", ""),
                "category": t.get("category", ""),
                "subcategory": t.get("subcategory", ""),
                "source_dimension": t.get("source_dimension", "unknown"),
                "matched_evidence": t.get("matched_unit", ""),
                "polarity": polarity,
                "confidence": t.get("confidence", "low"),
                # Direction Five (§3.2A): canonical metadata prefeeding
                "is_canonical": t.get("is_canonical", True),
                "canonical_source": t.get("canonical_source", "local_glossary"),
                "retrieval_method": t.get("retrieval_method", "unknown"),
                "retrieval_score": t.get("retrieval_score", t.get("score", 0.0)),
                "note": "",
            }
            if polarity == "positive":
                accept_tags.append(tag_info)
            elif polarity in ("negative", "contrast_negative"):
                wrong_tags.append({
                    "tag": t.get("en", ""),
                    "rejected_reason": f"unit_polarity={polarity}",
                    "source_dimension": t.get("source_dimension", ""),
                    "note": "",
                })
            else:
                unknown_tags.append({
                    "tag": t.get("en", ""),
                    "lookup_done": False,
                    "note": f"uncertain polarity: {polarity}",
                })

        # ── Step 3: TagReviewIR review (if enabled) ──
        tag_review_ir_failed = False
        checkpoint_profile = inputs.get("checkpoint_profile", "vanilla_sdxl")
        llm_carryover = []
        llm_dropped = []
        llm_coverage = []
        llm_warnings = []
        if enable_llm_review and accept_tags:
            try:
                from functional.common.llm.llm_client import LLMClient
                llm = LLMClient()
                (accept_tags, wrong_tags, unknown_tags, miss_tags,
                 llm_carryover, llm_dropped, llm_coverage, llm_warnings,
                 tag_review_ir_prompt_trace) = await self._tag_review_ir_classify(
                    llm, llm_config_id, visual_blueprint, accept_tags, wrong_tags, unknown_tags,
                    checkpoint_profile_name=checkpoint_profile,
                )
                # Store trace in response dict for audit
                self._tag_review_ir_prompt_trace = tag_review_ir_prompt_trace
            except Exception as e:
                _logger.warning("[tag_retrieve_review] TagReviewIR 审阅失败，使用原始召回结果 (confidence=raw): %s", e)
                # Downgrade all accept_tags confidence to "raw" so PromptAssemble knows data is unreviewed
                for t in accept_tags:
                    t["confidence"] = "raw"
                tag_review_ir_failed = True

        # ── Step 3.5: ToolRouter lookup for unknown tags (§5.2.2) ──
        resolved_unknown = []
        for t in unknown_tags:
            if isinstance(t, str):
                t = {"tag": t, "lookup_done": False, "note": ""}
            tag_name = t.get("tag", "")
            if not tag_name:
                continue
            try:
                from sdxl_assets.glossary.src.tool_router import ToolRouter
                router = ToolRouter()
                result = router.lookup(tag_name)
                if result["found"]:
                    t["lookup_done"] = True
                    t["lookup_source"] = result["source"]
                    if result.get("external_candidate"):
                        t["note"] = "external_candidate: verify before use"
                    # If found locally, reclassify as accept (was unknown, now known)
                    if result["source"] == "local":
                        tag_data = result.get("data", {})
                        accept_tags.append({
                            "tag": tag_name,
                            "category": tag_data.get("category", ""),
                            "source_dimension": t.get("source_dimension", "unknown"),
                            "matched_evidence": "(ToolRouter lookup)",
                            "polarity": "positive",
                            "confidence": "medium",
                            "note": "resolved from unknown via local lookup",
                        })
                        continue
                else:
                    t["lookup_done"] = True
                    t["lookup_source"] = "none"
            except Exception:
                pass
            resolved_unknown.append(t)
        unknown_tags = resolved_unknown

        # ── Build TagReviewIR output — unified path via LiteToFullAdapter ──
        # E2E and production both use this adapter. No more format fork.
        from sdxl_assets.glossary.src.tag_review_ir_adapter import LiteToFullAdapter

        # Build raw_tag_fallback
        fallback_tags = [
            t["tag"] for t in accept_tags
            if t.get("confidence", "raw") in ("high", "medium")
        ]
        if not fallback_tags:
            fallback_tags = [t["tag"] for t in accept_tags[:30]]
        raw_fallback = ", ".join(fallback_tags) if fallback_tags else ""

        face_descriptors: dict = {}

        if enable_llm_review and not tag_review_ir_failed and llm_carryover is not None:
            # ── LLM succeeded: build TagReviewIRV2 via LiteToFullAdapter ──
            # Build a lite-format dict from the LLM's classification output
            lite_data = {
                "meta": {
                    "producer_node": "tag_review_ir",
                    "version": "2.2.0",
                    "checkpoint_profile": checkpoint_profile,
                    "canonical_metadata_prefed": True,
                },
                "accepted_tags_lite": accept_tags,
                "rejected_tags_lite": wrong_tags,
                "creative_carryover": llm_carryover,
                "dropped_inferred_details": llm_dropped,
                "miss_tags": miss_tags,
                "coverage_audit": llm_coverage,
                "uncertain_tags": unknown_tags,
                "source_alignment_warnings": llm_warnings,
                "diagnostics": {
                    "tool_calls_count": getattr(self, "_tag_review_ir_prompt_trace", {}).get("tool_calls_count", 0),
                    "tool_exhausted": False,
                },
            }
            # Reconstruct full retrieved_tags list for adapter
            all_retrieved = (merged.get("high_confidence", []) +
                           merged.get("medium_confidence", []) +
                           merged.get("low_confidence", []))
            adapter = LiteToFullAdapter()
            tag_review = adapter.expand(lite_data, all_retrieved, visual_blueprint)
            tag_review["tag_review_ir_status"] = "ok"
        else:
            # ── LLM skipped or failed: build minimal dict ──
            tag_review = {
                "meta": {"producer_node": "tag_review_ir", "version": "2.2.0",
                         "checkpoint_profile": checkpoint_profile},
                "accepted_tags": accept_tags,
                "rejected_tags": wrong_tags,
                "miss_tags": miss_tags,
                "creative_carryover": [],
                "dropped_inferred_details": [],
                "uncertain_tags": unknown_tags,
                "coverage_audit": [],
                "source_alignment_warnings": [],
                "tool_trace": [],
                "diagnostics": {},
                "tag_review_ir_status": "llm_failed" if tag_review_ir_failed else "ok",
            }

        tag_review["tag_review_ir_status"] = tag_review.get("tag_review_ir_status",
            "llm_failed" if tag_review_ir_failed else "ok")
        tag_review["passthrough"] = {
            "text_elements": [],                                    # v2.0: fact_card 已移除
            "selected_loras_hint": None,
            "face_descriptors": face_descriptors,                  # v2.0: 统一为空
            "face_guard_status": {},                               # v2.0: safety 已移除
            "provenance_summary": {},                              # v2.0: provenance 已移除
            "panoramic_narrative": {},                             # v2.0: 已移除，参见 director_notes
            "director_notes": visual_blueprint.get("dimension_narratives", {}).get("director_notes", {}),
        }
        tag_review["raw_tag_fallback"] = raw_fallback

        # ── Schema validation (non-fatal) ──
        from sdxl_assets.glossary.src.tag_review_ir import TagReviewIRV2
        try:
            TagReviewIRV2.model_validate(tag_review)
        except Exception as e:
            _logger.warning("[tag_retrieve_review] TagReviewIRV2 validation warning (non-fatal): %s", e)

        acc_count = len(tag_review.get("accepted_tags", []))
        rej_count = len(tag_review.get("rejected_tags", []))
        cc_count = len(tag_review.get("creative_carryover", []))
        _logger.info("[tag_retrieve_review] 完成: accept=%d reject=%d carryover=%d miss=%d",
                     acc_count, rej_count, cc_count, len(tag_review.get("miss_tags", [])))

        # ── Phase 2.5B: attach prompt trace ──
        tag_review["_tag_review_ir_prompt_trace"] = getattr(self, "_tag_review_ir_prompt_trace", {})

        # ── v1.3: User-stated core guard + coverage binding ──
        tag_review["_route_corrections"] = _apply_deterministic_guards(
            visual_blueprint, tag_review
        )

        return {"tag_review": tag_review}

    async def _tag_review_ir_classify(
        self, llm, llm_config_id: str, blueprint: dict,
        accept_tags: list, wrong_tags: list, unknown_tags: list,
        checkpoint_profile_name: str = "vanilla_sdxl",
    ) -> tuple:
        """TagReviewIR: classify retrieved tags into accept/wrong/unknown/miss.

        The LLM is constrained to ONLY classify — no tag creation, no modification.
        MCP tools (lookup_tag, fetch_wiki, search_by_concept) are available for
        the LLM to verify tags before classifying.
        """
        import json as _json
        import logging as _logging
        _logger = _logging.getLogger(__name__)

        from sdxl_assets.glossary.src.mcp_tools import get_mcp_tools, MCPToolExecutor

        mcp_executor = MCPToolExecutor()
        mcp_tools = get_mcp_tools()

        dims = blueprint.get("dimension_narratives", {})
        director_notes = dims.get("director_notes", {})

        # ── Phase 2.5B: load system prompt from skill file ──
        OLD_SYSTEM_PROMPT_FALLBACK = (
            "You are a tag classifier for an SDXL image generation pipeline. "
            "Your ONLY job is to review retrieved tags and classify them. "
            "You MUST NOT create new tags or modify existing ones.\n\n"
            "Classification rules:\n"
            "- accept: tag is correct and relevant to the image description\n"
            "- wrong: tag is incorrect or incompatible with the context\n"
            "- unknown: cannot determine even after analysis (use lookup_tag tool if unsure)\n"
            "- miss: a concept clearly needed by the description is missing from retrieval\n"
            "  (for miss, provide concept + suggested_direction only, NOT canonical tag names)\n\n"
            "CRITICAL — Canonical Metadata Prefeeding (§3.2A):\n"
            "Every retrieved tag with is_canonical=true is ALREADY a verified local glossary entry.\n"
            "Do NOT call verify_canonical on retrieved candidates — they are pre-verified.\n"
            "Do NOT call lookup_tag on tags with is_canonical=true unless you need to understand their meaning.\n"
            "Only use tools for:\n"
            "  - Concepts MISSING from retrieved candidates (use search_by_concept)\n"
            "  - Tags with is_canonical=false or missing the field entirely\n"
            "  - Understanding unfamiliar tag meanings (use lookup_tag for definition, not verification)\n\n"
            "Available tools: verify_canonical (for unknown/miss concepts only), "
            "lookup_tag (for understanding unfamiliar tags), search_by_concept (for finding missing concepts).\n\n"
            "Output valid JSON with fields: accept_tags, wrong_tags, unknown_tags, miss_tags."
        )

        system_prompt_name = "old_hardcoded"
        system_prompt_version = "pre_phase2_5b"
        prompt_tier = "n/a"

        try:
            from .core.skill_loader import SkillLoader
            loader = SkillLoader()
            # detect tier from llm_config
            from functional.common.llm.llm_client import LLMClient
            tier = LLMClient._detect_tier_from_config(llm_config_id) if hasattr(LLMClient, '_detect_tier_from_config') else None
            if tier is None:
                # inline detect_tier fallback
                try:
                    llm_config = llm.get_llm_config_from_db(llm_config_id) if llm_config_id else {}
                    model = (llm_config.get("model") or llm_config.get("model_name") or "").lower()
                    provider = (llm_config.get("provider") or "").lower()
                    lite_markers = {"mini", "haiku", "flash", "8b", "7b", "lite"}
                    if any(m in model for m in lite_markers) or provider in ("local", "ollama", "llama"):
                        tier = "lite"
                    else:
                        tier = "strong"
                except Exception:
                    tier = "lite"
            prompt_tier = tier
            new_system = loader.load_skill("tag_review_ir", "en", tier=tier)
            if new_system:
                system = new_system
                system_prompt_name = f"tag_review_ir.{tier}.en.md"
                system_prompt_version = "phase2_5b_prompt_contract_v1"
                _logger.info("[tag_retrieve_review] Loaded skill: %s (tier=%s)", system_prompt_name, tier)
            else:
                system = OLD_SYSTEM_PROMPT_FALLBACK
                _logger.warning("[tag_retrieve_review] Skill file not found, using old hardcoded prompt")
        except Exception as e:
            system = OLD_SYSTEM_PROMPT_FALLBACK
            _logger.warning("[tag_retrieve_review] SkillLoader failed: %s — using old hardcoded prompt", e)

        # ── Phase 2.5B: inject runtime fields into user prompt ──
        # Build profile_context from prompt_profiles
        profile_context_str = ""
        try:
            from sdxl_assets.glossary.prompt_profiles import (
                get_auto_inject_set, get_protected_set,
                get_requires_explicit_intent_set, get_ambiguous_set,
            )
            auto_inject = get_auto_inject_set(checkpoint_profile_name)
            protected = get_protected_set(checkpoint_profile_name)
            explicit_intent = get_requires_explicit_intent_set(checkpoint_profile_name)
            ambiguous = get_ambiguous_set(checkpoint_profile_name)
            if auto_inject:
                profile_context_str += f"- auto_inject tokens (code will inject): {', '.join(sorted(auto_inject))}\n"
            if protected:
                profile_context_str += f"- protected tokens (do not reject): {', '.join(sorted(protected))}\n"
            if explicit_intent:
                profile_context_str += f"- explicit_intent_only tokens: {', '.join(sorted(explicit_intent))}\n"
            if ambiguous:
                profile_context_str += f"- ambiguous tokens: {', '.join(sorted(ambiguous))}\n"
        except Exception:
            pass

        # ── Phase 2: inject key_concepts + director_notes into user prompt ──
        # Build key_concepts section
        key_concepts = blueprint.get("key_concepts", [])
        kc_section = ""
        if key_concepts:
            kc_summary = []
            for kc in key_concepts:
                kc_summary.append({
                    "concept_id": kc.get("concept_id", ""),
                    "text_cn": kc.get("text_cn", ""),
                    "text_en": kc.get("text_en", ""),
                    "dimension": kc.get("dimension", ""),
                    "source": kc.get("source", "inferred"),
                    "importance": kc.get("importance", "decorative"),
                    "must_cover": kc.get("must_cover", False),
                    "evidence": kc.get("evidence", ""),
                })
            kc_section = (
                f"## key_concepts (from upstream LLM-0I)\n"
                f"Source priority: user_stated > visual_observed > inferred > defaulted\n"
                f"Check evidence text for 隐含/推断/可能 markers — if found, treat as inferred regardless of source field.\n"
                f"{_json.dumps(kc_summary, ensure_ascii=False)}\n\n"
            )

        # Build director_notes section
        dims = blueprint.get("dimension_narratives", {})
        director_notes = dims.get("director_notes", {}) or dims.get("custom", {})
        dn_section = ""
        if director_notes and (director_notes.get("en") or director_notes.get("cn")):
            dn_section = (
                f"## director_notes (semantic guide — NOT a canonical tag source)\n"
                f"EN: {director_notes.get('en', '')}\n"
                f"CN: {director_notes.get('cn', '')}\n\n"
            )

        user = (
            f"## checkpoint_profile: {checkpoint_profile_name}\n"
        )
        if profile_context_str:
            user += f"## profile_context\n{profile_context_str}\n"
        user += (
            f"## Image Description\n{director_notes.get('en', '')}\n\n"
            f"{dn_section}"
            f"{kc_section}"
            f"## Retrieved Tags (canonical_metadata_prefed=true — ALL tags with is_canonical=true are pre-verified)\n"
            f"DO NOT call verify_canonical on these tags. Only use tools for MISSING concepts or unfamiliar tags.\n"
            f"{_json.dumps(accept_tags[:40], ensure_ascii=False)}\n\n"
            "## Required Output\n"
            "1. For EVERY key_concept with must_cover=true OR importance=core: report coverage status in coverage_audit.\n"
            "2. MISSING concepts: call search_by_concept ONCE per missing must_cover concept. If not found → miss_tags (concept_cn/concept_en/direction only, NO fake canonical tag names).\n"
            "3. LLM-proposed tags: MUST be verify_canonical'd before entering accepted_tags. source=\"tool_verified\".\n"
            "4. SDXL pollution (blur/blurred/bokeh/low quality/bad anatomy): REJECT from accepted_tags.\n"
            "5. Mutual exclusion: at most ONE per slot (hair color, eye color, clothing class, etc.). User didn't specify → accept NONE.\n"
            "6. Tool failures: set diagnostics.verification_uncertain=true, put unverified items in uncertain_tags.\n"
            "Output JSON only, no explanation."
        )

        try:
            llm_config = llm.get_llm_config_from_db(llm_config_id) if llm_config_id else {}
        except Exception:
            llm_config = {}

        # ── Runtime tool budget: lite tier → max 3 tool calls ──
        _max_tool_calls = 3 if prompt_tier == "lite" else None

        response = await llm.chat(
            system, user, llm_config=llm_config,
            tools=mcp_tools,
            tool_executor=lambda name, args: mcp_executor.dispatch(name, args),
            max_tool_calls=_max_tool_calls,
            requested_max_tokens=16384,
        )
        text = response.get("content", "") if isinstance(response, dict) else str(response)

        try:
            text = text.strip()
            if text.startswith("```"):
                text = text.split("\n", 1)[-1].rsplit("```", 1)[0].strip()
            # Use raw_decode to handle multi-JSON responses
            decoder = _json.JSONDecoder()
            result, _ = decoder.raw_decode(text)
            if isinstance(result, dict):
                # Accept both full (accept_tags/wrong_tags) and lite (accepted_tags_lite/rejected_tags_lite) keys
                _raw_accept = result.get("accept_tags") or result.get("accepted_tags_lite") or accept_tags
                _raw_wrong = result.get("wrong_tags") or result.get("rejected_tags_lite") or wrong_tags
                _raw_unknown = result.get("unknown_tags") or result.get("uncertain_tags") or unknown_tags
                _raw_miss = result.get("miss_tags") or result.get("miss_tags_lite") or []
                new_accept = _normalize_tag_list(_raw_accept, accept_tags + wrong_tags + unknown_tags)
                new_wrong = _normalize_tag_list(_raw_wrong, accept_tags + wrong_tags + unknown_tags)
                new_unknown = _normalize_tag_list(_raw_unknown, accept_tags + wrong_tags + unknown_tags)
                new_miss = _normalize_tag_list(_raw_miss, [])
                # Extract lite-format carryover/dropped (bridge to full format)
                new_carryover = result.get("creative_carryover", [])
                new_dropped = result.get("dropped_inferred_details", [])
                new_coverage = result.get("coverage_audit", [])
                new_warnings = result.get("source_alignment_warnings", [])
                prompt_trace = {
                    "system_prompt_name": system_prompt_name,
                    "system_prompt_version": system_prompt_version,
                    "prompt_tier": prompt_tier,
                    "prompt_language": "en",
                    "checkpoint_profile_in_prompt": True,
                    "profile_context_in_prompt": bool(profile_context_str),
                    "tool_status": response.get("tool_status", "disabled"),
                    "tool_calls_count": response.get("tool_calls_count", 0),
                    "blocked_tool_call_count": response.get("blocked_tool_call_count", 0),
                    "tool_budget_enforced_by_runtime": response.get("tool_budget_enforced_by_runtime", False),
                    "max_tool_calls": response.get("max_tool_calls"),
                }
                return (new_accept, new_wrong, new_unknown, new_miss, new_carryover,
                        new_dropped, new_coverage, new_warnings, prompt_trace)
        except (_json.JSONDecodeError, ValueError):
            pass

        # ── Phase 2.5B: attach prompt trace to response (returned via last tuple element) ──
        prompt_trace = {
            "system_prompt_name": system_prompt_name,
            "system_prompt_version": system_prompt_version,
            "prompt_tier": prompt_tier,
            "prompt_language": "en",
            "checkpoint_profile_in_prompt": True,
            "profile_context_in_prompt": bool(profile_context_str),
            "parse_failed": True,
        }
        return accept_tags, wrong_tags, unknown_tags, [], [], [], [], prompt_trace

    @staticmethod
    def _empty_review(reason: str, status: str = "empty_blueprint") -> dict:
        return {
            "schema_version": "2.0.0",
            "source_blueprint_ref": "error",
            "tag_review_ir_status": status,
            "accept_tags": [],
            "wrong_tags": [],
            "unknown_tags": [],
            "miss_tags": [],
            "passthrough": {
                "text_elements": [],
                "selected_loras_hint": None,
                "face_descriptors": {},
                "face_guard_status": {},
                "provenance_summary": {},
                "panoramic_narrative": {},
                "director_notes": {},
            },
            "raw_tag_fallback": "",
            "_error": reason,
        }


def _normalize_tag_list(items: list, reference: list = None) -> list:
    """LLM may return tags as strings or minimal dicts — normalize to full dict format.

    Enriches LLM output with metadata from the original pre-LLM list when a tag
    name matches. Falls back to sensible defaults for required fields.

    Direction Five (§3.2A): carries forward is_canonical, canonical_source,
    retrieval_method, retrieval_score, zh_gloss, subcategory from reference.
    """
    ref_by_tag = {}
    if reference:
        for r in reference:
            tag = r.get("tag", "")
            if tag:
                ref_by_tag[tag] = r

    result = []
    for item in items:
        if isinstance(item, str):
            item = {"tag": item, "note": "", "source_dimension": "llm"}
        if isinstance(item, dict):
            tag_name = item.get("tag", "")
            ref = ref_by_tag.get(tag_name)
            if ref:
                for k in ("category", "matched_evidence", "polarity", "confidence",
                          "source_dimension", "rejected_reason", "lookup_done",
                          # Direction Five: canonical metadata carry-forward
                          "is_canonical", "canonical_source", "retrieval_method",
                          "retrieval_score", "zh_gloss", "subcategory"):
                    if k not in item and k in ref:
                        item[k] = ref[k]
            # Fill required fields that may not be in reference or the LLM output
            if "source_dimension" not in item:
                item["source_dimension"] = "llm"
            # Fill required fields with sensible defaults when LLM lite format omits them
            if "category" not in item:
                item["category"] = ref.get("category", "unknown") if ref else "unknown"
            if "matched_evidence" not in item:
                item["matched_evidence"] = ref.get("matched_evidence", item.get("tag", "")) if ref else item.get("tag", "")
            if "rejected_reason" not in item:
                item["rejected_reason"] = "TagReviewIR classified as wrong"
            if "suggested_direction" not in item:
                item["suggested_direction"] = item.get("concept") or item.get("concept_cn", "")
            # Bridge lite format (concept_cn) to full format (concept)
            if "concept" not in item and "concept_cn" in item:
                item["concept"] = item["concept_cn"]
            if "needs_canonical_lookup" not in item:
                item["needs_canonical_lookup"] = True
            # LLM may output 'tag' instead of 'concept' for miss_tags — normalize
            if "concept" not in item and "tag" in item:
                item["concept"] = item["tag"]
            # Direction Five: default canonical metadata for LLM-added tags
            if "is_canonical" not in item:
                item["is_canonical"] = False  # LLM-added, not pre-verified
            if "canonical_source" not in item:
                item["canonical_source"] = None
            result.append(item)
    return result


def _extract_face_descriptors(fact_card: dict) -> dict:
    """Extract face/hand quality descriptors from fact_card for PromptAssemble/Linter.

    This is quality assurance (防脸崩/防手崩), NOT content moderation (§0.5).
    """
    if not fact_card:
        return {}
    subjects = fact_card.get("subjects") or []
    face_entries = []
    for s in subjects:
        entry = {
            "id": s.get("id", ""),
            "face_classification": s.get("face_classification", ""),
            "safe_face_description_sdxl": s.get("safe_face_description_sdxl", []),
            "back_view": s.get("back_view", False),
        }
        face_entries.append(entry)
    return {"subjects": face_entries}


def _apply_deterministic_guards(blueprint: dict, tag_review: dict) -> list:
    """Apply deterministic post-processing guards to TagReviewIR output.

    Phase 1.2: User-stated core hard_visual concepts must not be dropped.
    Phase 2.2: Coverage evidence binding — covered_by_accepted_tag requires evidence.
    """
    corrections = []
    key_concepts = blueprint.get("key_concepts", [])
    dropped_items = tag_review.get("dropped", tag_review.get("dropped_inferred_details", []))
    miss_tags = tag_review.get("miss_tags", [])
    carryover = tag_review.get("creative_carryover", [])

    # ── Guard 1: user_stated core hard_visual NOT in dropped ──
    for kc in key_concepts:
        if not (kc.get("source") == "user_stated"
                and kc.get("importance") == "core"
                and kc.get("concept_layer", "hard_visual") == "hard_visual"):
            continue

        text_cn = kc.get("text_cn", "")
        concept_id = kc.get("concept_id", "")

        for d in dropped_items:
            d_text = d.get("concept_cn", d.get("text_cn", d.get("text", "")))
            if d_text and (d_text in text_cn or text_cn in d_text):
                # Remove from dropped; route to carryover or miss
                dropped_items.remove(d)
                if "可自然语言描述" in (d.get("reason", "") or kc.get("rationale", "")):
                    carryover.append({
                        "concept_cn": text_cn,
                        "concept_en": kc.get("text_en", ""),
                        "dimension": kc.get("dimension", ""),
                        "source_concept_id": concept_id,
                        "carryover_type": "art_direction",
                        "strength": "medium",
                        "reason": "user_stated core hard_visual rescued from dropped",
                    })
                else:
                    miss_tags.append({
                        "concept_cn": text_cn,
                        "concept_en": kc.get("text_en", ""),
                        "dimension": kc.get("dimension", ""),
                        "source_concept_id": concept_id,
                        "direction": kc.get("text_cn", ""),
                        "reason": "user_stated core hard_visual — no canonical tag found",
                    })
                corrections.append({
                    "concept_id": concept_id, "text_cn": text_cn,
                    "action": "move_from_dropped",
                    "reason": "user_stated core hard_visual must not be dropped",
                })

    # ── Guard 2: coverage audit evidence binding ──
    coverage = tag_review.get("coverage_audit", [])
    accepted_tags = tag_review.get("accept_tags", tag_review.get("accepted_tags", []))
    accepted_en = {t.get("tag", t.get("tag_en", "")) for t in accepted_tags}

    for ci, item in enumerate(coverage):
        status = item.get("status", "")
        if status != "covered_by_accepted_tag":
            continue
        covering = item.get("covering_tags", []) or []
        matched = item.get("matched_tags", []) or []
        # Check evidence
        has_evidence = (
            (covering and all(ct in accepted_en for ct in covering)) or
            (matched and all(mt in accepted_en for mt in matched))
        )
        if not has_evidence:
            # Downgrade coverage status
            layer = next((kc.get("concept_layer") for kc in key_concepts
                         if kc.get("concept_id") == item.get("concept_id")), "hard_visual")
            new_status = {
                "hard_visual": "missing_no_canonical",
                "soft_director": "deferred_to_prompt_assemble",
                "assembly_guidance": "intentionally_deferred",
            }.get(layer, "missing_no_canonical")
            item["status"] = new_status
            item["_auto_corrected"] = True
            item["_correction_reason"] = f"no evidence in covering_tags or matched_tags"
            corrections.append({
                "concept_id": item.get("concept_id", ""),
                "action": "coverage_downgrade",
                "old_status": "covered_by_accepted_tag",
                "new_status": new_status,
                "reason": "no covering evidence",
            })

    return corrections


if __name__ == "__main__":
    import asyncio, json, argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("--json", type=str, help="JSON input")
    args = parser.parse_args()
    if args.json:
        inputs = json.loads(args.json)
        plugin = TagRetrieveReviewPlugin()
        result = asyncio.run(plugin.execute(inputs, {}))
        print(json.dumps(result, ensure_ascii=False, indent=2))
