"""blueprint_to_pony 冒烟测试（skill 落盘 + 元数据，不调 LLM）。"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent.parent.parent))

from functional.visual_blueprint_system.blueprint_to_pony.core.skill_loader import load_skill


def test_pony_skill_exists():
    content = load_skill("pony_translator", "zh")
    assert content is not None
    assert "score_9" in content


def test_pony_metadata():
    from functional.visual_blueprint_system.blueprint_to_pony.plugin import BlueprintToPonyPlugin
    p = BlueprintToPonyPlugin()
    assert p.metadata.name == "blueprint_to_pony"
    assert "prompt" in p.get_output_schema().model_fields


def test_pony_empty_ir():
    import asyncio
    from functional.visual_blueprint_system.blueprint_to_pony.plugin import BlueprintToPonyPlugin
    p = BlueprintToPonyPlugin()
    out = asyncio.run(p.execute({"visual_blueprint": {}}, {}))
    assert out["prompt"] == ""
    assert out["safety_report"]["status"] == "fail"
