"""可编辑字段注册表 — 声明每个节点类型的哪些字段可编辑、编辑后如何级联失效。

根据 IMPLEMENTATION_PLAN §7 设计，提供：
- get_editable_fields(node_type) → List[EditableFieldSpec]
- is_field_editable(node_type, json_path) → bool
- validate_edit_patch(node_type, patch) → 拒绝非法编辑

规则遵从 §7.1 默认策略 + §7.2 节点映射。
"""

from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Callable, Dict, List, Optional


class EditMode(str, Enum):
    EDITABLE = "editable"
    READONLY = "readonly"
    SELECT_CANDIDATE = "select_candidate"
    EDIT_AS_UNVERIFIED = "edit_as_unverified_candidate"
    EDIT_PARAMS_ONLY = "edit_params_only"


class InvalidationScope(str, Enum):
    SELF = "self"
    DOWNSTREAM = "downstream"
    RESOLVER_REVERIFY = "resolver_reverify"
    RENDERER_RERUN = "renderer_rerun"
    LINTER_RERUN = "linter_rerun"


@dataclass
class EditableFieldSpec:
    node_type: str             # 节点类型（插件名）
    json_path: str             # JSON path 如 "scene" 或 "positive_prompt"
    edit_mode: EditMode
    invalidate_scope: InvalidationScope = InvalidationScope.DOWNSTREAM
    validator: Optional[Callable[[Any], Optional[str]]] = None  # 返回 None=通过, str=错误信息
    user_label: str = ""
    help_text: str = ""


# ── 内置只读字段（跨所有节点类型） ──

_READONLY_FIELDS = frozenset({
    "provenance", "diagnostics", "risk_flags", "schema_version",
    "output_schema_version", "node_impl_version", "model_family",
    "provider", "provider_post_count", "token_verified",
    "evidence_level", "canonical_tag", "series_tag",
    "verification_result", "source_language",
    # ComfyUI renderer output artifacts (§7.2): 只能重跑 renderer，不可直接编辑
    "image_artifact_hash", "rendered_output", "image_path",
    "image_url", "model_checkpoint_identity", "workflow_execution_log",
})


# ── 节点类型 → 可编辑字段 ──

NODE_EDITABLE_REGISTRY: Dict[str, List[EditableFieldSpec]] = {
    # ── intent_blueprint / VisualBlueprintIR 节点 (§7.2) ──
    "intent_blueprint": [
        EditableFieldSpec("intent_blueprint", "scene", EditMode.EDITABLE,
                          InvalidationScope.DOWNSTREAM, user_label="场景"),
        EditableFieldSpec("intent_blueprint", "subject", EditMode.EDITABLE,
                          InvalidationScope.DOWNSTREAM, user_label="主体"),
        EditableFieldSpec("intent_blueprint", "composition", EditMode.EDITABLE,
                          InvalidationScope.DOWNSTREAM, user_label="构图"),
        EditableFieldSpec("intent_blueprint", "style_intent", EditMode.EDITABLE,
                          InvalidationScope.DOWNSTREAM, user_label="风格意图"),
        EditableFieldSpec("intent_blueprint", "mood", EditMode.EDITABLE,
                          InvalidationScope.DOWNSTREAM, user_label="氛围"),
        EditableFieldSpec("intent_blueprint", "camera", EditMode.EDITABLE,
                          InvalidationScope.DOWNSTREAM, user_label="镜头"),
        EditableFieldSpec("intent_blueprint", "lighting_intent", EditMode.EDITABLE,
                          InvalidationScope.DOWNSTREAM, user_label="光照意图"),
        EditableFieldSpec("intent_blueprint", "user_constraints", EditMode.EDITABLE,
                          InvalidationScope.DOWNSTREAM, user_label="用户约束"),
    ],

    # ── blueprint_sanitizer (§7.2) ──
    "blueprint_sanitizer": [
        EditableFieldSpec("blueprint_sanitizer", "*", EditMode.READONLY,
                          InvalidationScope.SELF,
                          help_text="Sanitizer 输出为系统派生层，不可直接编辑。请回上游 IR 节点修改。"),
    ],

    # ── blueprint_critic (§7.2) ──
    "blueprint_critic": [
        EditableFieldSpec("blueprint_critic", "*", EditMode.READONLY,
                          InvalidationScope.SELF,
                          help_text="Critic 判定不可手动修改。请回上游 IR 编辑后重跑。"),
    ],

    # ── external_asset_resolver / Node R (§7.2) ──
    "external_asset_resolver": [
        EditableFieldSpec("external_asset_resolver", "selected_candidate_id", EditMode.SELECT_CANDIDATE,
                          InvalidationScope.RESOLVER_REVERIFY, user_label="选择候选"),
        EditableFieldSpec("external_asset_resolver", "edit_query", EditMode.EDIT_AS_UNVERIFIED,
                          InvalidationScope.RESOLVER_REVERIFY, user_label="修改查询词"),
        EditableFieldSpec("external_asset_resolver", "manual_canonical_tag", EditMode.EDIT_AS_UNVERIFIED,
                          InvalidationScope.RESOLVER_REVERIFY, user_label="手动输入 token",
                          help_text="手动输入的 canonical_tag 不会直接标 verified，将重新进入 provider 核验。"),
    ],

    # ── anima_intent_assembler (§7.2) ──
    "anima_intent_assembler": [
        EditableFieldSpec("anima_intent_assembler", "positive_prompt", EditMode.EDITABLE,
                          InvalidationScope.LINTER_RERUN, user_label="正向提示词"),
        EditableFieldSpec("anima_intent_assembler", "negative_prompt", EditMode.EDITABLE,
                          InvalidationScope.LINTER_RERUN, user_label="负向提示词"),
        EditableFieldSpec("anima_intent_assembler", "generation_settings.seed", EditMode.EDITABLE,
                          InvalidationScope.RENDERER_RERUN, user_label="种子"),
        EditableFieldSpec("anima_intent_assembler", "generation_settings.width", EditMode.EDITABLE,
                          InvalidationScope.RENDERER_RERUN, user_label="宽度"),
        EditableFieldSpec("anima_intent_assembler", "generation_settings.height", EditMode.EDITABLE,
                          InvalidationScope.RENDERER_RERUN, user_label="高度"),
        EditableFieldSpec("anima_intent_assembler", "generation_settings.steps", EditMode.EDITABLE,
                          InvalidationScope.RENDERER_RERUN, user_label="步数"),
        EditableFieldSpec("anima_intent_assembler", "generation_settings.cfg", EditMode.EDITABLE,
                          InvalidationScope.RENDERER_RERUN, user_label="CFG"),
        EditableFieldSpec("anima_intent_assembler", "generation_settings.sampler", EditMode.EDITABLE,
                          InvalidationScope.RENDERER_RERUN, user_label="采样器"),
        EditableFieldSpec("anima_intent_assembler", "generation_settings.scheduler", EditMode.EDITABLE,
                          InvalidationScope.RENDERER_RERUN, user_label="调度器"),
    ],

    # ── anima_renderer_linter (§7.2) ──
    "anima_renderer_linter": [
        EditableFieldSpec("anima_renderer_linter", "*", EditMode.READONLY,
                          InvalidationScope.SELF,
                          help_text="Linter 结果不可手动修改。请回上游 assembler 编辑 prompt 后重跑。"),
    ],

    # ── ComfyUI renderer (§7.2) ──
    "comfyui_renderer": [
        EditableFieldSpec("comfyui_renderer", "seed", EditMode.EDITABLE,
                          InvalidationScope.RENDERER_RERUN, user_label="种子"),
        EditableFieldSpec("comfyui_renderer", "steps", EditMode.EDITABLE,
                          InvalidationScope.RENDERER_RERUN, user_label="步数"),
        EditableFieldSpec("comfyui_renderer", "cfg", EditMode.EDITABLE,
                          InvalidationScope.RENDERER_RERUN, user_label="CFG"),
        EditableFieldSpec("comfyui_renderer", "sampler", EditMode.EDITABLE,
                          InvalidationScope.RENDERER_RERUN, user_label="采样器"),
        EditableFieldSpec("comfyui_renderer", "scheduler", EditMode.EDITABLE,
                          InvalidationScope.RENDERER_RERUN, user_label="调度器"),
        EditableFieldSpec("comfyui_renderer", "width", EditMode.EDITABLE,
                          InvalidationScope.RENDERER_RERUN, user_label="宽度"),
        EditableFieldSpec("comfyui_renderer", "height", EditMode.EDITABLE,
                          InvalidationScope.RENDERER_RERUN, user_label="高度"),
        EditableFieldSpec("comfyui_renderer", "batch_size", EditMode.EDITABLE,
                          InvalidationScope.RENDERER_RERUN, user_label="批次大小"),
        EditableFieldSpec("comfyui_renderer", "workflow_preset", EditMode.EDITABLE,
                          InvalidationScope.RENDERER_RERUN, user_label="工作流预设"),
    ],
}


def get_editable_fields(node_type: str) -> List[EditableFieldSpec]:
    """获取某节点类型的可编辑字段声明。未注册的节点类型默认所有字段只读。"""
    return NODE_EDITABLE_REGISTRY.get(node_type, [
        EditableFieldSpec(node_type, "*", EditMode.READONLY, InvalidationScope.SELF,
                          help_text="此节点类型未注册可编辑字段，所有输出只读。"),
    ])


def is_field_editable(node_type: str, json_path: str) -> bool:
    """检查字段是否可编辑。"""
    fields = get_editable_fields(node_type)
    for f in fields:
        if f.edit_mode == EditMode.READONLY:
            if f.json_path == "*" or f.json_path == json_path:
                return False
            continue
        if f.json_path == json_path or f.json_path == "*":
            return True
    # 匹配默认只读字段
    field_name = json_path.split(".")[-1]
    if field_name in _READONLY_FIELDS:
        return False
    return True  # 未注册的普通字段默认允许编辑


def validate_edit_patch(node_type: str, patch: Dict[str, Any]) -> Dict[str, Any]:
    """校验编辑 patch，返回 {valid: bool, errors: [...], invalid_scopes: [...]}。

    规则：
    - 只读字段不可编辑
    - edit_mode=READONLY 的节点不可编辑任何字段
    - edit_mode=EDIT_AS_UNVERIFIED 的字段自动标记 requires_reverify
    - edit_mode=EDIT_PARAMS_ONLY 只允许参数编辑
    """
    fields = get_editable_fields(node_type)
    errors: List[str] = []
    warnings: List[str] = []
    invalid_scopes: List[str] = []
    modified_fields: List[EditableFieldSpec] = []

    # 检查是否有全局只读锁
    has_readonly_lock = any(
        f.json_path == "*" and f.edit_mode == EditMode.READONLY for f in fields
    )
    if has_readonly_lock:
        errors.append(f"节点类型 '{node_type}' 的输出不可编辑。{fields[0].help_text if fields else ''}")

    for json_path, new_value in patch.items():
        # 检查默认只读字段
        field_name = json_path.split(".")[-1]
        if field_name in _READONLY_FIELDS:
            errors.append(f"字段 '{json_path}' 为系统只读字段，不可编辑。")
            continue

        # 查找字段声明
        matched = None
        for f in fields:
            if f.json_path == json_path:
                matched = f
                break

        if matched is None:
            # 未注册字段：默认允许编辑
            modified_fields.append(EditableFieldSpec(
                node_type, json_path, EditMode.EDITABLE, InvalidationScope.DOWNSTREAM,
            ))
            continue

        if matched.edit_mode == EditMode.READONLY:
            errors.append(f"字段 '{json_path}' 为只读字段，不可编辑。{matched.help_text or ''}")
            continue

        if matched.edit_mode == EditMode.EDIT_PARAMS_ONLY and not json_path.startswith("params."):
            errors.append(f"节点 '{node_type}' 仅允许编辑参数。")
            continue

        if matched.edit_mode == EditMode.EDIT_AS_UNVERIFIED:
            warnings.append(
                f"字段 '{json_path}' 将作为未核验候选重新进入 provider 验证。"
            )

        if matched.edit_mode == EditMode.SELECT_CANDIDATE:
            warnings.append(
                f"字段 '{json_path}' 的选择将触发 resolver 重校验。"
            )

        # 运行自定义 validator
        if matched.validator:
            err = matched.validator(new_value)
            if err:
                errors.append(f"字段 '{json_path}' 校验失败: {err}")
                continue

        modified_fields.append(matched)

    # 聚合失效范围（取最广）
    for mf in modified_fields:
        if mf.invalidate_scope.value not in invalid_scopes:
            invalid_scopes.append(mf.invalidate_scope.value)

    return {
        "valid": len(errors) == 0,
        "errors": errors,
        "warnings": warnings,
        "invalid_scopes": invalid_scopes,
        "modified_field_count": len(modified_fields),
    }
