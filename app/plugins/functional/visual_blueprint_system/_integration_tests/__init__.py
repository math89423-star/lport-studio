"""Visual Blueprint System 集成测试

按 visual_blueprint_system_plan.md §13.3 和 §14.6:
- 工作流 A: Intent → Cloud Translator
- 工作流 B: Vision → Flux Translator
- 工作流 C: Vision + Intent(reference_blueprint) → Cloud Translator
- 工作流 D: Vision(style_reference) → SDXL Translator
- schema parity: 5 份 schemas.py 副本两两一致
- CLI byte-equal: 5 个节点 CLI 单跑 ≡ plugin.execute()
"""
