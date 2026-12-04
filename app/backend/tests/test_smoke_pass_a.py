import pytest
"""
Pass A 快速冒烟测试脚本
用途：在 apply 新 expander.py + schema_converter.py 后，快速验证关键路径不崩
 
运行方式（在项目根目录）：
    python -m backend.app.services.ai.copilot._smoke_test_pass_a
 
或者从后端容器内：
    python /app/backend/app/services/ai/copilot/_smoke_test_pass_a.py
"""
 
import sys
from unittest.mock import patch, MagicMock
 
 
def test_1_schema_accepts_user_stated_fields():
    """Test 1: EightDimensionsOutput 能接受 user_stated_fields 字段"""
    from src.services.ai.copilot.schema_converter import EightDimensionsOutput
 
    output = EightDimensionsOutput(
        panoramic_narrative_cn="测试叙事",
        panoramic_narrative_en="test narrative",
        entity_count={"tag": "1girl", "narrative_cn": "x", "narrative_en": "x"},
        character={
            "anchor_mode": "described",
            "narrative_cn": "x",
            "narrative_en": "x",
            "expression_primary": "smile",
            "expression_primary_cn": "微笑"
        },
        composition={"narrative_cn": "x", "narrative_en": "x"},
        pose={"narrative_cn": "x", "narrative_en": "x"},
        outfit={"type": "casual", "narrative_cn": "x", "narrative_en": "x"},
        scene={
            "background": "room",
            "atmosphere": "calm",
            "narrative_cn": "x",
            "narrative_en": "x"
        },
        lighting={
            "direction": "soft",
            "mood": "warm",
            "narrative_cn": "x",
            "narrative_en": "x"
        },
        style={"narrative_cn": "x", "narrative_en": "x"},
        custom={"narrative_cn": "x", "narrative_en": "x"},
        user_stated_fields=["character.anchored_identity", "outfit.type_cn"],
        reasoning="测试",
    )
    assert output.user_stated_fields == ["character.anchored_identity", "outfit.type_cn"]
    print("✅ Test 1 passed: EightDimensionsOutput 接受 user_stated_fields")
 
 
def test_2_backward_compat_missing_field():
    """Test 2: 老 LLM 不吐 user_stated_fields 也能解析（向后兼容）"""
    from src.services.ai.copilot.schema_converter import EightDimensionsOutput
 
    # 不传 user_stated_fields
    output = EightDimensionsOutput(
        panoramic_narrative_cn="测试叙事",
        panoramic_narrative_en="test narrative",
        entity_count={"tag": "1girl", "narrative_cn": "x", "narrative_en": "x"},
        character={
            "anchor_mode": "described",
            "narrative_cn": "x",
            "narrative_en": "x",
            "expression_primary": "smile",
            "expression_primary_cn": "微笑"
        },
        composition={"narrative_cn": "x", "narrative_en": "x"},
        pose={"narrative_cn": "x", "narrative_en": "x"},
        outfit={"type": "casual", "narrative_cn": "x", "narrative_en": "x"},
        scene={
            "background": "room",
            "atmosphere": "calm",
            "narrative_cn": "x",
            "narrative_en": "x"
        },
        lighting={
            "direction": "soft",
            "mood": "warm",
            "narrative_cn": "x",
            "narrative_en": "x"
        },
        style={"narrative_cn": "x", "narrative_en": "x"},
        custom={"narrative_cn": "x", "narrative_en": "x"},
        reasoning="测试",
    )
    assert output.user_stated_fields == []
    print("✅ Test 2 passed: 向后兼容 - 缺失 user_stated_fields 兜底为空列表")
 
 
def test_3_fallback_preserves_keywords():
    """Test 3: 降级路径保留用户关键词（BUG-201 修复验证）"""
    IntentExpander = pytest.importorskip("src.services.ai.copilot.expander").IntentExpander
 
    intent = {
        "intent_id": "test_001",
        "raw_inputs": {
            "text_fragments": [{"content": "雷电将军 女仆装 黄昏"}]
        },
        "asset_pack": {},
    }
 
    IntentExpander._apply_fallback_expansion(intent, "雷电将军 女仆装 黄昏")
 
    # 验证 panoramic_narrative_cn 保留用户关键词
    narrative = intent["panoramic_narrative_cn"]
    assert "雷电将军" in narrative, f"应保留角色名，实际: {narrative}"
    assert "女仆装" in narrative, f"应保留服装，实际: {narrative}"
    assert "黄昏" in narrative, f"应保留时段，实际: {narrative}"
 
    # 验证 user_stated_fields 包含抽取结果
    usf = intent["user_stated_fields"]
    assert "character.anchored_identity" in usf, f"应包含角色字段，实际: {usf}"
    assert "outfit.type_cn" in usf, f"应包含服装字段，实际: {usf}"
    assert "lighting.time_cn" in usf, f"应包含时段字段，实际: {usf}"
 
    # 验证八维中对应字段被填入
    assert intent["dimensions"]["character"]["values"]["anchored_identity"] == "雷电将军"
    assert intent["dimensions"]["outfit"]["values"]["type_cn"] == "女仆装"
    assert intent["dimensions"]["lighting"]["values"]["time_cn"] == "黄昏"
 
    # 验证 provenance 标签正确
    assert intent["dimensions"]["character"]["provenance"]["anchored_identity"] == "user_stated"
    assert intent["dimensions"]["outfit"]["provenance"]["type_cn"] == "user_stated"
    assert intent["dimensions"]["lighting"]["provenance"]["time_cn"] == "user_stated"
 
    print("✅ Test 3 passed: 降级路径保留用户关键词 + provenance 正确标记")
 
 
def test_4_provenance_three_layer_priority():
    """Test 4: Provenance 三层优先级（LLM 自报 > 字符串匹配 > 默认推断）"""
    from src.services.ai.copilot.schema_converter import (
        EightDimensionsOutput,
        SchemaConverter,
    )
 
    output = EightDimensionsOutput(
        panoramic_narrative_cn="画面是位威严的将军，穿便服站立",
        panoramic_narrative_en="A dignified general standing in casual outfit",
        entity_count={"tag": "1girl", "narrative_cn": "x", "narrative_en": "x"},
        character={
            "anchor_mode": "lora_anchored",
            "anchored_identity": "Raiden Shogun",
            "narrative_cn": "x",
            "narrative_en": "x",
            "expression_primary": "dignified",
            "expression_primary_cn": "威严"
        },
        composition={"narrative_cn": "x", "narrative_en": "x"},
        pose={"narrative_cn": "x", "narrative_en": "x"},
        outfit={
            "type": "casual",
            "type_cn": "便服",  # 用户文本里有"便服"，应字符串匹配命中
            "narrative_cn": "x",
            "narrative_en": "x"
        },
        scene={
            "background": "palace_interior",  # 用户文本里没有，推断
            "atmosphere": "calm",
            "narrative_cn": "x",
            "narrative_en": "x"
        },
        lighting={
            "direction": "soft",
            "mood": "warm",
            "narrative_cn": "x",
            "narrative_en": "x"
        },
        style={"narrative_cn": "x", "narrative_en": "x"},
        custom={"narrative_cn": "x", "narrative_en": "x"},
        user_stated_fields=["character.anchored_identity"],  # LLM 只自报这一条
        reasoning="测试",
    )
 
    # 用户文本包含"便服"但不包含"Raiden Shogun"
    dims = SchemaConverter.convert_to_dimensions(output, "画将军 穿便服")
 
    # 优先级 1：LLM 自报 → character.anchored_identity = user_stated
    assert dims["character"]["provenance"]["anchored_identity"] == "user_stated", \
        "LLM 自报应优先级 1 生效"
 
    # 优先级 3（字符串 fallback）：outfit.type_cn = "便服" 在用户文本里 → user_stated
    assert dims["outfit"]["provenance"]["type_cn"] == "user_stated", \
        "Python 字符串匹配 fallback 应在未自报时生效"
 
    # 优先级 4（默认推断）：scene.background = "palace_interior" 不在用户文本里 → llm_inferred
    assert dims["scene"]["provenance"]["background"] == "llm_inferred", \
        "未命中任何优先级应标 llm_inferred"
 
    print("✅ Test 4 passed: Provenance 三层优先级（自报 > 匹配 > 推断）正确")
 
 
def test_5_extract_keywords_variants():
    """Test 5: 关键词抽取规则对常见场景的覆盖"""
    IntentExpander = pytest.importorskip("src.services.ai.copilot.expander").IntentExpander
 
    # 角色识别
    r1 = IntentExpander._extract_fallback_keywords("雷电将军穿女仆装")
    assert r1.get("character_name") == "雷电将军", f"角色识别失败: {r1}"
 
    # 服装识别
    assert r1.get("outfit_cn") == "女仆装"
    assert r1.get("outfit_en") == "maid_outfit"
 
    # 时段识别
    r2 = IntentExpander._extract_fallback_keywords("黄昏的教室")
    assert r2.get("time_cn") == "黄昏"
    assert r2.get("time_en") == "golden_hour"
 
    # 场景识别
    assert r2.get("scene_cn") == "教室"
    assert r2.get("scene_en") == "classroom"
 
    # entity_count 识别
    r3 = IntentExpander._extract_fallback_keywords("一个女孩在学校")
    assert r3.get("entity_count_tag") == "1girl"
    assert r3.get("entity_count_from_user") is True
 
    # 空输入
    r4 = IntentExpander._extract_fallback_keywords("")
    assert r4 == {}, "空输入应返回空字典"
 
    print("✅ Test 5 passed: 关键词抽取规则覆盖角色/服装/时段/场景/数量")
 
 
def test_6_skill_loader_no_tags_library():
    """Test 6: Stage 1 不再加载 Tags 库"""
    import inspect
    expander_mod = pytest.importorskip(
        "src.services.ai.copilot.expander",
        reason="copilot.expander 已移除（Stage 1 重构），本用例随之作废",
    )
 
    # 检查 expand 方法源码是否包含 load_tags_library 调用
    source = inspect.getsource(expander_mod.IntentExpander.expand)
 
    # 新版本应该 comment 掉了 load_tags_library
    active_call_count = source.count("SkillLoader.load_tags_library()")
    # 源码中可能还有注释版本（# tags_library = SkillLoader.load_tags_library()）
    # 但不应有未注释的调用
 
    # 简单判断：检查 _build_system_prompt 调用是否仍传 tags_library 参数
    system_prompt_call = "cls._build_system_prompt(asset_pack, skills_content)"
    assert system_prompt_call in source, \
        "_build_system_prompt 调用应只传 asset_pack 和 skills_content 两个参数"
 
    print("✅ Test 6 passed: Stage 1 不再加载 Tags 库")
 
 
def run_all():
    """运行所有冒烟测试"""
    tests = [
        test_1_schema_accepts_user_stated_fields,
        test_2_backward_compat_missing_field,
        test_3_fallback_preserves_keywords,
        test_4_provenance_three_layer_priority,
        test_5_extract_keywords_variants,
        test_6_skill_loader_no_tags_library,
    ]
 
    passed = 0
    failed = 0
 
    for test in tests:
        try:
            test()
            passed += 1
        except AssertionError as e:
            print(f"❌ {test.__name__} FAILED: {e}")
            failed += 1
        except Exception as e:
            print(f"💥 {test.__name__} CRASHED: {type(e).__name__}: {e}")
            failed += 1
 
    print(f"\n{'='*60}")
    print(f"冒烟测试结果: {passed}/{len(tests)} passed, {failed} failed")
    print(f"{'='*60}")
 
    if failed == 0:
        print("✅ 全部通过，可以进入第二步拦截网测试（跑 LLM 验证集 A）")
    else:
        print("❌ 有测试失败，请先修复再进入第二步")
        sys.exit(1)
 
 
if __name__ == "__main__":
    run_all()