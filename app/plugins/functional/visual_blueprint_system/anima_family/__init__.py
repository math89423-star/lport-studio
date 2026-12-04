"""
Anima Family Pipeline — IR-after downstream for Anima (CircleStone Labs / Comfy Org) DiT model.

Architecture (per ANIMA_LOCAL_AGENT_EXECUTION_BLUEPRINT_V0_1):
  VisualBlueprintIR (upper half, existing, untouched)
    -> Node 0: AnimaIRReadinessValidator  (pre-validation, no IR mutation)
    -> Node 1: AnimaIntentAssembler       (thin LLM assembly)
    -> Node 2: AnimaRendererLinter        (deterministic render + hard gate lint)
    -> AnimaRenderPackage                 (positive/negative/settings/provenance)
    -> ComfyWorkflowInjectorRunner        (real ComfyUI workflow injection)

Hard boundaries:
  - Anima is independent model_family="anima", NOT an SDXL profile.
  - Final output: positive_prompt (string) + negative_prompt (string) + settings + provenance.
  - Forbidden SDXL fields: text_g, text_l, break_chunks, BREAK, clip_g, clip_l.
  - No subclassing SDXL renderer; no if model_family=="anima" hacks.
"""
