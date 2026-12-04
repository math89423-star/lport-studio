"""CLI 单跑 ≡ plugin.execute() byte-equal 验证

按 visual_blueprint_system_plan.md §13.3 要求。
对 5 个插件分别验证 CLI 输出与 execute() 输出 byte-equal。

注意：成功路径（LLM 调用）需要真实后端，此处测试错误路径（无需 LLM）。
成功路径 byte-equal 在集成测试阶段由工作流测试覆盖。
"""

import asyncio
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

PACKAGES = [
    "intent_blueprint",
    "vision_blueprint",
    "blueprint_to_cloud",
    "blueprint_to_flux",
    "blueprint_to_sdxl",
]

BASE = Path(__file__).parent.parent  # visual_blueprint_system/
PROJECT_ROOT = BASE.parent.parent.parent.parent  # visual_blueprint_system → functional → plugins → app → root


# =============================================================================
# 辅助函数
# =============================================================================

def _normalize_output(data: dict) -> dict:
    """递归移除动态字段（created_at 等），使 CLI vs execute() 可比较。"""
    if isinstance(data, dict):
        return {k: _normalize_output(v) for k, v in data.items() if k != "created_at"}
    if isinstance(data, list):
        return [_normalize_output(item) for item in data]
    return data


def _run_cli(pkg: str, inputs: dict) -> dict:
    """通过 CLI 运行 plugin 并返回解析后的 JSON 输出。"""
    module_path = f"app.plugins.functional.visual_blueprint_system.{pkg}.plugin"
    cmd = [
        sys.executable, "-m", module_path,
        "--json", json.dumps(inputs, ensure_ascii=False),
    ]
    env = os.environ.copy()
    env["PYTHONIOENCODING"] = "utf-8"
    # CLI subprocess 需要 project root + app/plugins/functional 在 PYTHONPATH
    # 才能解析 from common.llm.llm_client import ... 等插件内相对导入
    pythonpath_parts = [
        str(PROJECT_ROOT),
        str(PROJECT_ROOT / "app" / "plugins" / "functional"),
        str(PROJECT_ROOT / "app" / "backend"),
    ]
    existing = env.get("PYTHONPATH", "")
    if existing:
        pythonpath_parts.insert(0, existing)
    env["PYTHONPATH"] = os.pathsep.join(pythonpath_parts)
    result = subprocess.run(
        cmd, capture_output=True, timeout=30,
        cwd=str(PROJECT_ROOT),
        text=True, encoding="utf-8",
        env=env,
    )
    if result.returncode != 0:
        raise RuntimeError(f"CLI failed (rc={result.returncode}): {result.stderr}")
    # stdout 可能混杂 GPU monitor / NVML 初始化日志。
    # 日志行以 [ 开头（时间戳），JSON 以 { 开头。取第一个 { 作为 JSON 起点。
    stdout = result.stdout
    brace_idx = stdout.find("{")
    if brace_idx == -1:
        raise RuntimeError(f"CLI stdout 中未找到 JSON 输出: {stdout[:500]}")
    return json.loads(stdout[brace_idx:])


def _run_execute(pkg: str, inputs: dict) -> dict:
    """通过 plugin.execute() 运行并返回结果。"""
    import importlib
    mod = importlib.import_module(f"app.plugins.functional.visual_blueprint_system.{pkg}.plugin")
    # 通过 module 暴露的类名获取 plugin 类
    class_name_map = {
        "intent_blueprint": "IntentBlueprintPlugin",
        "vision_blueprint": "VisionBlueprintPlugin",
        "blueprint_to_cloud": "BlueprintToCloudPlugin",
        "blueprint_to_flux": "BlueprintToFluxPlugin",
        "blueprint_to_sdxl": "BlueprintToSDXLPlugin",
    }
    cls = getattr(mod, class_name_map[pkg])
    plugin = cls()
    return asyncio.run(plugin.execute(inputs, {}))


# =============================================================================
# 错误路径 byte-equal（所有 5 个节点）
# =============================================================================

@pytest.mark.parametrize("pkg", PACKAGES)
def test_cli_empty_input_equals_execute(pkg: str):
    """空输入时 CLI 输出 ≡ execute() 输出。"""
    cli_out = _run_cli(pkg, {})
    exe_out = _run_execute(pkg, {})
    assert _normalize_output(cli_out) == _normalize_output(exe_out), f"{pkg}: CLI vs execute 不一致\nCLI: {cli_out}\nEXE: {exe_out}"


# =============================================================================
# Translator 节点特定错误路径
# =============================================================================

TRANSLATOR_NODES = ["blueprint_to_cloud", "blueprint_to_flux", "blueprint_to_sdxl"]


@pytest.mark.parametrize("pkg", TRANSLATOR_NODES)
def test_translator_cli_empty_blueprint(pkg: str):
    """translator 节点空 blueprint 输入 CLI ≡ execute()。"""
    cli_out = _run_cli(pkg, {"visual_blueprint": {}})
    exe_out = _run_execute(pkg, {"visual_blueprint": {}})
    assert _normalize_output(cli_out) == _normalize_output(exe_out), f"{pkg}: CLI vs execute 不一致"


# =============================================================================
# Intent / Vision 节点特定错误路径
# =============================================================================

def test_intent_cli_empty_text():
    """Intent 节点空文本输入 CLI ≡ execute()。"""
    inputs = {"user_intent_text": ""}
    cli_out = _run_cli("intent_blueprint", inputs)
    exe_out = _run_execute("intent_blueprint", inputs)
    assert _normalize_output(cli_out) == _normalize_output(exe_out)


def test_vision_cli_empty_image_path():
    """Vision 节点空 image_path 输入 CLI ≡ execute()。"""
    inputs = {"image_path": ""}
    cli_out = _run_cli("vision_blueprint", inputs)
    exe_out = _run_execute("vision_blueprint", inputs)
    assert _normalize_output(cli_out) == _normalize_output(exe_out)
