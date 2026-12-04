"""Prompt .md 文件解析器: LAYER/CONDITION 锚点提取 + 缓存。

四个 *_chat_system.md 文件独立维护: Full × 2 (pipeline/creative) + Lite × 2。
Lite 文件直接打开审查, 不再从 Full 派生。
"""
from __future__ import annotations

import os
import re
from typing import Dict, Any, List
from src.utils.logger import global_logger


_DOMAIN_PLACEHOLDERS = {
    "pipeline": {
        "1": {"available_node_types"},
        "2": set(),  # 模型列表已移至按需注入 (CONDITION:model_list)
        "3": {"node_count", "edge_count", "edge_list", "selected_nodes", "execution_status", "truncation_notice", "instance_status"},
    },
    "pipeline_lite": {
        "1": {"available_node_types"},
        "2": set(),  # 模型列表按需注入 (同 pipeline)
        "3": {"node_count", "edge_count", "edge_list", "selected_nodes", "execution_status", "truncation_notice", "instance_status"},
    },
    "creative": {
        "1": set(),  # Layer 1 纯静态, 无占位符
        "2": {"available_templates"},  # 模板列表常驻 (很小), 模型列表已移至按需注入
        "3": {"mode", "template_id", "template_name", "model_family", "param_count", "schema_summary", "values_summary", "instance_status"},
    },
    "creative_lite": {
        "1": set(),  # Layer 1 纯静态, 无占位符
        "2": {"available_templates"},  # 模板列表常驻
        "3": {"mode", "template_id", "template_name", "model_family", "param_count", "schema_summary", "values_summary", "instance_status"},
    },
    "query": {
        "1": set(),  # 纯静态身份+规则, 无占位符
        "2": set(),  # 查询模式无会话级上下文
        "3": set(),  # 查询模式无动态状态
    },
    "query_lite": {
        "1": set(),  # 纯静态身份+规则, 无占位符
        "2": set(),  # 查询模式无会话级上下文
        "3": set(),  # 查询模式无动态状态
    },
}

# 旧名兼容 (pipeline 专属)
_LAYER_EXPECTED_PLACEHOLDERS = _DOMAIN_PLACEHOLDERS["pipeline"]

# 提取 {placeholder_name} 格式的占位符 (不含 {{ 转义)
_PLACEHOLDER_RE = re.compile(r'(?<!\{)\{([a-zA-Z_][a-zA-Z0-9_]*)\}(?!\})')


def _safe_format(template: str, **kwargs) -> str:
    """安全格式化: 仅替换 kwargs 中的已知占位符, 其余花括号保持原样。

    解决 str.format() 在模板含 JSON 示例代码块时误将花括号
    当作占位符导致 KeyError 的问题。
    """
    result = template
    for key, value in kwargs.items():
        result = result.replace('{' + key + '}', str(value))
    return result

_PROMPT_DIR = os.path.join(os.path.dirname(__file__), "prompts")
_DOMAIN_PROMPT_FILES = {
    "pipeline": "pipeline_chat_system.md",
    "pipeline_lite": "pipeline_chat_system_lite.md",
    "creative": "creative_chat_system.md",
    "creative_lite": "creative_chat_system_lite.md",
    "query": "query_chat_system.md",
    "query_lite": "query_chat_system_lite.md",
}
# 延迟加载缓存
_DOMAIN_TEMPLATES: dict[str, dict[str, str]] = {}


def _parse_layers_from_md(domain: str = "pipeline") -> dict[str, str]:
    """从 {domain}_chat_system.md 按 <!-- LAYER:N --> 锚点解析三层模板。

    这是 prompt 的唯一入口 —— 不再有任何独立的 Python 模板常量。

    Returns:
        {"1": layer1_template, "2": layer2_template, "3": layer3_template}

    Raises:
        RuntimeError: .md 文件缺失 / 锚点缺失或重复 / 占位符与白名单不匹配
    """
    if domain not in _DOMAIN_PROMPT_FILES:
        raise RuntimeError(f"未知 chat domain: {domain}")

    filename = _DOMAIN_PROMPT_FILES[domain]
    prompt_path = os.path.join(_PROMPT_DIR, filename)

    try:
        with open(prompt_path, "r", encoding="utf-8") as f:
            md_content = f.read()
    except FileNotFoundError:
        raise RuntimeError(
            f"{filename} 缺失: {prompt_path} —— "
            f"这是 {domain} prompt 的唯一信源, 必须存在"
        )

    # ── 按锚点切分 ──
    anchor_re = re.compile(r'<!-- LAYER:(\d) [^-]+-->')
    matches = list(anchor_re.finditer(md_content))

    if not matches:
        raise RuntimeError(
            f"{filename} 中未找到任何 <!-- LAYER:N --> 锚点, 无法解析"
        )

    found_layers: set[str] = set()
    layers: dict[str, str] = {}

    for i, match in enumerate(matches):
        layer_num = match.group(1)
        if layer_num in found_layers:
            raise RuntimeError(
                f"{filename} 中 LAYER:{layer_num} 锚点重复"
            )
        found_layers.add(layer_num)

        start = match.end()
        end = matches[i + 1].start() if i + 1 < len(matches) else len(md_content)
        content = md_content[start:end].strip()
        layers[layer_num] = content

    # ── 锚点完整性检查 ──
    required = {"1", "2", "3"}
    missing = required - found_layers
    if missing:
        raise RuntimeError(
            f"{filename} 缺少 LAYER 锚点: {sorted(missing)}"
        )
    extra = found_layers - required
    if extra:
        raise RuntimeError(
            f"{filename} 含未知 LAYER 锚点: {sorted(extra)}"
        )

    # ── 占位符白名单检查 ──
    expected = _DOMAIN_PLACEHOLDERS.get(domain, {})
    for layer_num, expected_ph in expected.items():
        template = layers[layer_num]
        actual = set(_PLACEHOLDER_RE.findall(template))
        if actual != expected_ph:
            missing_ph = expected_ph - actual
            extra_ph = actual - expected_ph
            msgs = []
            if missing_ph:
                msgs.append(f"缺少占位符: {sorted(missing_ph)}")
            if extra_ph:
                msgs.append(f"多余占位符: {sorted(extra_ph)}")
            raise RuntimeError(
                f"{filename} LAYER:{layer_num} 占位符不匹配 —— "
                + "; ".join(msgs)
            )

    return layers


def _get_layer_templates(domain: str) -> dict[str, str]:
    """获取 domain 对应的三层模板 (延迟加载+缓存)。

    所有 domain (含 _lite) 均直接从同名 .md 文件加载。
    """
    if domain not in _DOMAIN_TEMPLATES:
        _DOMAIN_TEMPLATES[domain] = _parse_layers_from_md(domain)
    return _DOMAIN_TEMPLATES[domain]


# ── CONDITION 块缓存 (按 domain) ──
_CONDITION_CACHE: dict[str, dict[str, str]] = {}


def _parse_conditions_from_md(domain: str = "pipeline") -> dict[str, str]:
    """从 {domain}_chat_system.md 按 <!-- CONDITION:name --> 锚点解析条件块。

    条件块不参与三层 prompt 的缓存前缀逻辑 —— 它们单独缓存，
    由意图门控决定是否注入到消息链中。

    Returns:
        {"topology": "...", "param_modify": "...", ...}

    与 _parse_layers_from_md 互不干扰 —— 条件锚点在 LAYER 解析时
    被当作普通文本忽略，LAYER 锚点在条件解析时也被忽略。
    """
    filename = _DOMAIN_PROMPT_FILES[domain]
    prompt_path = os.path.join(_PROMPT_DIR, filename)

    try:
        with open(prompt_path, "r", encoding="utf-8") as f:
            md_content = f.read()
    except FileNotFoundError:
        raise RuntimeError(
            f"{filename} 缺失: {prompt_path} —— "
            f"无法解析 {domain} 条件块"
        )

    cond_re = re.compile(r'<!-- CONDITION:(\w+) [^-]*-->')
    end_re = re.compile(r'<!-- ENDCONDITION -->')

    conditions: dict[str, str] = {}
    for match in cond_re.finditer(md_content):
        name = match.group(1)
        start = match.end()
        end_match = end_re.search(md_content[start:])
        if end_match:
            end = start + end_match.start()
            content = md_content[start:end].strip()
            if content:  # 跳过空块 (如 model_list 由代码层生成)
                conditions[name] = content

    return conditions


def _get_condition_blocks(domain: str) -> dict[str, str]:
    """获取 domain 对应的条件块 (延迟加载+缓存)。

    所有 domain (含 _lite) 均直接从同名 .md 文件加载。
    """
    if domain not in _CONDITION_CACHE:
        _CONDITION_CACHE[domain] = _parse_conditions_from_md(domain)
    return _CONDITION_CACHE[domain]
