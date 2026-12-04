"""h3_prompt 确定性门禁测试（纯函数 + 节点 execute，无需 LLM/DB）。"""
import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent.parent.parent))

from functional.h3_prompt.renderer import render_h3_t2va, lint_h3
from functional.h3_prompt.plugin import H3PromptPlugin


def test_render_ok():
    h3 = render_h3_t2va("粉发女仆", "cute pink-haired maid girl", "白纸变出女仆", "点击领红包养女仆")
    assert lint_h3(h3) == []


def test_render_cut_8s():
    h3 = render_h3_t2va("t", "look", "钩子", "CTA", duration_s=8)
    assert "[Shot 2] At 00:04.000" in h3


def test_node_execute_ok():
    plugin = H3PromptPlugin()
    out = asyncio.run(plugin.execute({
        "title": "粉发女仆", "look_en": "cute pink-haired maid girl",
        "hook_cn": "白纸变出女仆", "cta_cn": "点击领红包养女仆",
        "aspect": "3:4", "duration_s": 8}, {}))
    assert "integrated_multimodal_description" in out["h3_prompt"]
    assert out["h3_report"]["warnings"] == []
