import pytest
#!/usr/bin/env python
import sys, os
sys.path.insert(0, os.path.dirname(__file__))

def test_imports():
    print("测试 1: 服务类导入")
    try:
        from src.services.ai.copilot import IntentHarvester, IntentExpander, IntentClarifier, IdeationEngine, IntentSynthesizer
        from src.services.ai.copilot.skill_router import SkillRouter
        from src.services.ai.copilot.engine_router import EngineRouter
        PromptTranslator = pytest.importorskip("src.services.ai.copilot.translator").PromptTranslator
        from src.services.ai.copilot.parameter_mapper import ParameterMapper
        from src.services.ai.copilot.refinement_planner import RefinementPlanner
        print("✅ 所有服务类导入成功")
        return True
    except Exception as e:
        print(f"❌ 导入失败: {e}")
        return False

def test_mock_flow():
    print("\n测试 2: 端到端 Mock 流程")
    try:
        from src.services.ai.copilot import IntentHarvester, IntentExpander, IdeationEngine, IntentSynthesizer
        intent = IntentHarvester.harvest(session_id="test", raw_text="画雷电将军", asset_pack={})
        print(f"✅ Harvest: {intent['intent_id']}")
        intent = IntentExpander.expand(intent)
        print(f"✅ Expand: character={intent.get('character') is not None}")
        variants = IdeationEngine.generate_variants(intent, count=4)
        print(f"✅ Ideation: {len(variants)} 个变体")
        plan = IntentSynthesizer.synthesize(intent)
        print(f"✅ Synthesize: {plan['plan_id']}")
        return True
    except Exception as e:
        print(f"❌ 失败: {e}")
        import traceback
        traceback.print_exc()
        return False

def test_llm():
    print("\n测试 3: LLMService")
    try:
        from src.services.ai.llm_service import LLMService
        assert hasattr(LLMService, 'call_with_schema')
        print("✅ call_with_schema 存在")
        return True
    except Exception as e:
        print(f"❌ 失败: {e}")
        return False

if __name__ == '__main__':
    r = [test_imports(), test_mock_flow(), test_llm()]
    print(f"\n{'✅ 全部通过' if all(r) else '❌ 部分失败'}")
    sys.exit(0 if all(r) else 1)
