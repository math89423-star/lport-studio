"""
Anima pipeline nodes.

Node 0: AnimaIRReadinessValidator  — pre-validation, no IR mutation
Node 1: AnimaIntentAssembler       — thin LLM assembly layer
Node 2: AnimaRendererLinter        — deterministic renderer + hard gate linter
ComfyWorkflowInjectorRunner        — real ComfyUI workflow injection and execution
"""

from .anima_ir_readiness_validator import validate_ir_readiness, quick_check
from .anima_intent_assembler import assemble_plan, decompose_to_atoms, norm_atom
from .anima_renderer_linter import render_package, lint_package
from .comfy_workflow_injector_runner import run_workflow, inject_prompts_sync

__all__ = [
    "validate_ir_readiness",
    "quick_check",
    "assemble_plan",
    "render_package",
    "lint_package",
    "run_workflow",
    "inject_prompts_sync",
]
