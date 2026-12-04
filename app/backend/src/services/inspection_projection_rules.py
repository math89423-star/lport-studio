# backend/app/services/inspection_projection_rules.py
"""节点投影白名单 — 每个已知节点的输出字段投影规则。

未知节点不展开完整字段，仅保留 node_id/node_type/status/input_keys/output_keys/output_size_stats。
"""

NODE_PROJECTION_RULES: dict[str, list[str]] = {
    "intent_blueprint": [
        "user_intent",
        "scene",
        "characters",
        "style",
        "lighting",
        "composition",
        "constraints",
        "negative_constraints",
    ],
    "vision_blueprint": [
        "subject",
        "background",
        "camera",
        "lighting",
        "palette",
        "layout",
        "style",
        "mood",
    ],
    "blueprint_sanitizer": [
        "status",
        "errors",
        "warnings",
        "corrected_fields",
        "removed_fields",
    ],
    "blueprint_critic": [
        "status",
        "risk_level",
        "issues",
        "suggestions",
    ],
    "external_asset_resolver": [
        "resolved_assets",
        "unresolved_assets",
        "character_tokens",
        "franchise_tokens",
        "artist_tags",
        "confidence",
        "sacred_tokens",
    ],
    "anima_intent_assembler": [
        "key_concepts",
        "positive_prompt_draft",
        "negative_prompt_draft",
        "preserved_tokens",
        "resolution_intent",
    ],
    "anima_renderer_linter": [
        "pass",
        "errors",
        "warnings",
        "sacred_token_check",
        "final_prompt_length",
    ],
    "prompt_assemble": [
        "final_positive_prompt",
        "final_negative_prompt",
        "params_summary",
        "sacred_tokens_present",
    ],
    "text_output": [
        "positive_prompt",
        "negative_prompt",
        "width",
        "height",
        "steps",
        "cfg",
        "sampler",
        "scheduler",
        "seed",
    ],
}


def get_projection_keys(node_type: str) -> list[str] | None:
    """返回节点类型的投影字段白名单。None 表示未知节点。"""
    return NODE_PROJECTION_RULES.get(node_type)
