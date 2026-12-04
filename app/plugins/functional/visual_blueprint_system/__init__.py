"""Visual Blueprint System — 6 节点统一管线

前置 → IR 结构化 → 审查 → 标签 → 组装 → 翻译

  1. intent_divergence     — 意图发散 (Phase 2 新增): 原始意图 → 全景叙事文本
  2. intent_blueprint      — IR 结构化: 叙事文本 → SlimBlueprintIR (15维)
  3. blueprint_critic      — 蓝图审查 (可选)
  4. tag_retrieve_review   — 标签检索审阅
  5. prompt_assemble       — 提示词组装
  6. translators           — blueprint_to_sdxl / blueprint_to_flux / blueprint_to_cloud
  +  vision_blueprint      — 图片 → VisualBlueprintIR (独立分支)
  +  blueprint_sanitizer   — 蓝图清洗 (可选)
"""
