"""测试 Blueprint to Cloud schemas.py 与其他 4 份副本的 parity

按 visual_blueprint_ir_v1.md §11 要求。
"""

import pytest
import json


def test_schema_loadable():
    """验证 schemas.py 可正常加载"""
    from app.plugins.functional.visual_blueprint_system.blueprint_to_cloud.schemas import VisualBlueprintIR
    assert VisualBlueprintIR is not None


def test_schema_parity_with_all_copies():
    """验证 5 份 schemas.py 副本的 model_json_schema() 输出完全一致"""
    from app.plugins.functional.visual_blueprint_system.intent_blueprint.schemas import VisualBlueprintIR as IR_Intent
    from app.plugins.functional.visual_blueprint_system.vision_blueprint.schemas import VisualBlueprintIR as IR_Vision
    from app.plugins.functional.visual_blueprint_system.blueprint_to_cloud.schemas import VisualBlueprintIR as IR_Cloud
    from app.plugins.functional.visual_blueprint_system.blueprint_to_flux.schemas import VisualBlueprintIR as IR_Flux
    from app.plugins.functional.visual_blueprint_system.blueprint_to_sdxl.schemas import VisualBlueprintIR as IR_SDXL

    schemas = [
        ("intent_blueprint", IR_Intent),
        ("vision_blueprint", IR_Vision),
        ("blueprint_to_cloud", IR_Cloud),
        ("blueprint_to_flux", IR_Flux),
        ("blueprint_to_sdxl", IR_SDXL),
    ]

    # 获取所有 schema dumps
    dumps = [(name, schema.model_json_schema()) for name, schema in schemas]

    # 序列化为 JSON 字符串（排序 key 保证一致性）
    json_dumps = [(name, json.dumps(dump, sort_keys=True)) for name, dump in dumps]

    # 验证所有副本与第一个完全一致
    baseline_name, baseline_json = json_dumps[0]
    for name, schema_json in json_dumps[1:]:
        assert schema_json == baseline_json, (
            f"Schema mismatch: {name} differs from {baseline_name}. "
            f"All 5 copies of schemas.py MUST be identical."
        )
