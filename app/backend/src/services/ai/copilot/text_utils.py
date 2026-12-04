"""文本处理工具: emoji 剥离 + 来源声明校验 — 从 chat_service.py 提取。\n\n保留原行号兼容的导入路径。\n"""
from __future__ import annotations

import re
import json
from typing import Dict, Any, List, Optional

_EMOJI_RE = re.compile(
    "["
    "\U0001F600-\U0001F64F"   # 表情符号 (Emoticons: 😀-🙏)
    "\U0001F300-\U0001F5FF"   # 杂项符号与象形文字 (🌀-🗿)
    "\U0001F680-\U0001F6FF"   # 交通与地图 (🚀-🛿)
    "\U0001F1E0-\U0001F1FF"   # 旗帜字母 (🇠-🇿)
    "\U0001F900-\U0001F9FF"   # 补充符号与象形文字 (🤀-🧿)
    "\U0001FA00-\U0001FA6F"   # 象棋/扩展符号 (🨀-🩯)
    "\U0001FA70-\U0001FAFF"   # 扩展-A 符号 (🩰-🫿)
    "\U00002600-\U000027BF"   # 杂项符号 (☀-➿)
    "\U0000FE00-\U0000FE0F"   # 变体选择符 (︀-️)
    "\U0000200D"              # 零宽连接符 (ZWJ, emoji 组合用)
    "\U0001F3FB-\U0001F3FF"   # 肤色修饰符 (🏻-🏿)
    # 单码点 emoji 字符 (避免大范围覆盖)
    "\U000000A9"              # ©
    "\U000000AE"              # ®
    "\U0000203C"              # ‼
    "\U00002049"              # ⁉
    "\U00002122"              # ™
    "\U00002139"              # ℹ
    "\U00002328-\U0000232A"   # ⌨-〉
    "\U000023CF"              # ⏏
    "\U000023E9-\U000023F3"   # ⏩-⏳
    "\U000023F8-\U000023FA"   # ⏸-⏺
    "\U000024C2"              # Ⓜ
    "\U000025AA-\U000025AB"   # ▪ ▫
    "\U000025B6"              # ▶
    "\U000025C0"              # ◀
    "\U000025FB-\U000025FE"   # ◻-◾
    "\U00002934-\U00002935"   # ⤴ ⤵
    "\U00002B05-\U00002B07"   # ← ↑ → ↓
    "\U00002B1B-\U00002B1C"   # ⬛ ⬜
    "\U00002B50"              # ⭐
    "\U00002B55"              # ⭕
    "\U00003030"              # 〰
    "\U0000303D"              # 〽
    "\U00003297"              # ㊗
    "\U00003299"              # ㊙
    "\U0001F000-\U0001F02F"   # 麻将/多米诺 (🀀-🀿)
    "\U0001F0A0-\U0001F0FF"   # 扑克牌 (🂠-🃿)
    "\U0001F100-\U0001F1FF"   # Enclosed 补 (🄀-🇿)
    "\U0001F200-\U0001F251"   # 带圈表意文字 (🈀-🉑)
    "]"
    "|[\U0001F1E6-\U0001F1FF]{2}"   # 国旗序列 (2 个 Regional Indicator)
)


def _strip_emoji(text: str) -> str:
    """从文本中移除所有 emoji 字符 (含国旗/肤色/ZWJ 组合)。

    不依赖 LLM 遵守提示词指令 —— 即使模型无视"禁止 emoji"规则,
    此函数在持久化/返回前硬过滤, 确保前端永不会收到含 emoji 的回复。
    """
    if not text:
        return text
    result = _EMOJI_RE.sub('', text)
    # 清理可能留下的多余空格 (emoji 被移除后可能留下连续空格)
    result = re.sub(r'  +', ' ', result)
    return result.strip()


# ── 来源校验: 轻量正则后处理 (裁定一 Layer 1) ───────────────────────────
# 0-LLM, 确定性。诚实边界: 只能抓模式化声明 (X~Y 范围/推荐值/版本号/@token),
# 抓不住自然语言断言 ("Anima 族对步数敏感" 等)。

# "描述而非执行" 模式 — 8B 常见: 声称调了工具但实际没调
# 仅在本轮无工具调用时触发 (false positive risk: 模型在引用上一轮的工具结果)
_TOOL_PRETEASE_PATTERNS = [
    r'(?:我将|我来|让我|我来帮你|正在|马上)(?:调用|使用|查询|搜索|查找|检索|查一下|搜一下)',
    r'(?:let me|I will|I\'ll|going to)\s+(?:search|call|look\s*up|check|query|find|use)',
    r'(?:正在|马上|立即)(?:查询|搜索|检索|调用)',
    r'我先(?:查|搜|调|找)',
]

# 自我确证措辞 — 本轮无工具调用时剥离
_SELF_VERIFY_PATTERNS = [
    r'检索验证了(我的)?(判断|分析|结论|说法)',
    r'(我的)?(分析|判断|结论)与检索结果高度一致',
    r'已(经)?交叉验证',
    r'交叉验证(了|确认|过)',
    r'(检索|搜索)结果(也)?证实(了)?',
    r'这(也)?验证了(我的)?(判断|说法|分析)',
    r'与我(之前)?的?(分析|判断|结论)(完全)?一致',
    r'证实了(我|之前)的(判断|分析|推测)',
]

# 强声明模式 (数值范围/推荐值/版本号)
_STRONG_CLAIM_PATTERNS = [
    # X~Y 数值范围 (含中文单位): "CFG 7~9", "步数 20~30", "CFG scale 3.5~7"
    re.compile(
        r'(CFG\s*(scale)?\s*\d+\.?\d*\s*[~\-—]\s*\d+\.?\d*)',
        re.IGNORECASE,
    ),
    re.compile(
        r'(步数|steps?)\s*\d+\.?\d*\s*[~\-—]\s*\d+\.?\d*',
        re.IGNORECASE,
    ),
    re.compile(
        r'(降噪|denoising?)\s*\d+\.?\d*\s*[~\-—]\s*\d+\.?\d*',
        re.IGNORECASE,
    ),
    # 推荐/建议 + 值: "推荐 Euler a", "建议使用 DPM++", "推荐 1024x1024"
    re.compile(
        r'(推荐|建议|最好|最佳|优先(?:选择|使用)?)\s*[:：]?\s*([一-鿿\w\s\+]+?(?:采样器|scheduler|sampler|模型|checkpoint|LoRA|尺寸|分辨率))?',
        re.IGNORECASE,
    ),
    # 版本号: "v1.5", "SDXL 1.0", "Animagine 4.0"
    re.compile(
        r'\b(v?\d+\.\d+[\w.]*)\b',
    ),
    # schema 外参数名 (英文 key 模式)
    re.compile(
        r'`([a-z_][a-z0-9_]*)`\s*(?:参数|设置|选项|值)',
        re.IGNORECASE,
    ),
    # @token (角色名前加 @ 嫌疑)
    re.compile(
        r'@([a-zA-Z_][a-zA-Z0-9_ ]{1,40})',
    ),
]


def _parse_json_field(raw_value: str | dict[str, Any] | None) -> dict[str, Any]:
    """安全解析可能是 JSON 字符串或已是 dict 的字段值。"""
    if raw_value is None:
        return {}
    if isinstance(raw_value, dict):
        return raw_value
    try:
        return json.loads(raw_value)
    except (json.JSONDecodeError, TypeError):
        return {}


def _build_source_corpus(context: dict[str, Any], tool_results: list[dict[str, Any]], search_results: list[dict[str, Any]]) -> str:
    """Build a flat text corpus from all available sources for claim matching."""
    parts = []

    # Context: values_summary + schema_summary
    values = context.get("values_summary", "")
    if values and values != "无":
        parts.append(values)
    schema_s = context.get("schema_summary", "")
    if schema_s and schema_s != "无":
        parts.append(schema_s)
    template_name = context.get("template_name", "")
    if template_name:
        parts.append(template_name)

    # Tool results (truncated preview)
    for tr in (tool_results or []):
        parts.append(tr.get("result_preview", ""))

    # Web search results
    for sr in (search_results or []):
        parts.append(sr.get("title", ""))
        parts.append(sr.get("snippet", ""))

    return "\n".join(parts)


def _strip_unsourced_claims(
    reply: str,
    context: dict[str, Any],
    tool_results: list[dict[str, Any]],
    search_results: list[dict[str, Any]],
) -> str:
    """裁定一 Layer 1: 剥离/降级无工具来源的强声明.

    Args:
        reply: LLM 原始回复文本
        context: 前端上报上下文 (values_summary / schema_summary / template_name)
        tool_results: 本轮 function calling 工具返回 [{tool_name, args, result_preview}]
        search_results: web_search 返回 [{title, url, snippet}]

    Returns:
        处理后的 reply, 含降级标注和剥离。
    """
    if not reply:
        return reply

    had_tool_calls = bool(tool_results)

    # ── 0. "描述而非执行" 检测 — 8B 常见失败模式 ──
    # 声称要调工具但实际没调: 在本轮无工具调用时, 剥离此类措辞并追加提醒
    if not had_tool_calls:
        pretense_stripped = False
        for pat in _TOOL_PRETEASE_PATTERNS:
            if re.search(pat, reply):
                reply = re.sub(pat, '[已剥离: 声称查询但未实际调用工具]', reply)
                pretense_stripped = True
        if pretense_stripped:
            reply += (
                "\n\n[系统提示] 上一轮回复中声称查询但未实际调用工具。"
                "如需查询请直接调用对应工具, 不要描述'我将...'。"
            )

    # ── 1. 自我确证措辞剥离 ──
    # 仅在无工具调用的轮次做: 没调工具却说"检索验证了" = 编造
    if not had_tool_calls:
        for pat in _SELF_VERIFY_PATTERNS:
            reply = re.sub(pat, '[已剥离: 未经工具核实的自我确证]', reply)

    # ── 2. @角色token 剥离 ──
    # 从 tool_results 提取角色 token (is_artist=false 的实体)
    character_tokens = set()
    for tr in (tool_results or []):
        if tr.get("tool_name") == "lookup_character":
            preview = tr.get("result_preview", "")
            # 提取 anima_character_token 值 (可能在 JSON 中)
            for m in re.finditer(r'anima_character_token["\s:]+([^"\",}\]]+)', preview):
                token = m.group(1).strip()
                if token and token != "null":
                    character_tokens.add(token.lower())
            # 也提取 danbooru_tag
            for m in re.finditer(r'danbooru_tag["\s:]+([^"\",}\]]+)', preview):
                token = m.group(1).strip().replace("_", " ")
                if token and token != "null":
                    character_tokens.add(token.lower())
            # 提取 name 字段
            for m in re.finditer(r'"name"["\s:]+([^"\",}\]]+)', preview):
                name = m.group(1).strip()
                if name and name != "null":
                    character_tokens.add(name.lower())

    if character_tokens:
        for ctoken in sorted(character_tokens, key=len, reverse=True):
            # 匹配 @ctoken (不区分大小写), 但不在代码块/URL 中
            escaped = re.escape(ctoken)
            reply = re.sub(
                rf'@({escaped})',
                lambda m: f'[已剥离@: {m.group(1)} 是角色token非画师] {m.group(1)}',
                reply,
                flags=re.IGNORECASE,
            )

    # ── 3. 强声明降级: 与 source corpus 做差集 ──
    source_corpus = _build_source_corpus(context, tool_results, search_results)

    # 3a. 数值范围 (CFG 7~9 / 步数 20~30)
    for claim_re in _STRONG_CLAIM_PATTERNS[:3]:  # 前 3 个是数值范围
        for m in claim_re.finditer(reply):
            claim_text = m.group(0)
            # Check if the numeric value appears in source corpus
            nums = re.findall(r'\d+\.?\d*', claim_text)
            found_all = all(n in source_corpus for n in nums)
            if not found_all and claim_text not in source_corpus:
                # Don't modify here — we'll do it below with a single pass
                pass

    # 3b. 单次替换: 扫全文中不在 source 的数值范围建议
    def _downgrade_range(match):
        full = match.group(0)
        nums = re.findall(r'\d+\.?\d*', full)
        # 如果所有数值都在 source_corpus 中出现过 → 有来源, 保留
        if all(n in source_corpus for n in nums):
            return full
        return f"{full} (据一般经验, 未经工具核实)"

    for claim_re in _STRONG_CLAIM_PATTERNS[:3]:
        reply = claim_re.sub(_downgrade_range, reply)

    # 3c. 推荐语句降级
    def _downgrade_recommend(match):
        full = match.group(0)
        # Check if recommendation target appears in source
        target = match.group(2) if match.group(2) else ""
        rest = full.replace(match.group(1), "").strip(": :：")
        if rest in source_corpus or target in source_corpus:
            return full
        return f"{full} (据一般经验, 未经工具核实)"

    reply = _STRONG_CLAIM_PATTERNS[3].sub(_downgrade_recommend, reply)

    # ── 4. schema 外参数剥离 ──
    schema_keys = set()
    schema_raw = context.get("schema_summary", "")
    if schema_raw:
        # schema_summary 格式: "key1: label1 (type, range), key2: label2 (...)"
        for key_m in re.finditer(r'\b([a-z][a-z0-9_]{2,})\b', schema_raw):
            schema_keys.add(key_m.group(1))
    # 也加入 context 的 values_summary 中的 key (当前值的 key 一定是合法参数)
    values_raw = context.get("values_summary", "")
    if values_raw and values_raw != "无":
        try:
            values_dict = _parse_json_field(values_raw)
            if isinstance(values_dict, dict):
                schema_keys.update(values_dict.keys())
        except (json.JSONDecodeError, TypeError):
            pass

    # 已知合法参数白名单 (通用, 不属于某 schema 但常见)
    KNOWN_VALID_KEYS = {
        'steps', 'cfg', 'sampler_name', 'scheduler', 'seed',
        'width', 'height', 'batch_size', 'denoising', 'clip_skip',
        'prompt', 'negative_prompt', 'model', 'checkpoint',
    }
    schema_keys.update(KNOWN_VALID_KEYS)

    # 查找 `key` 参数 模式且 key 不在 schema_keys 中
    for m in _STRONG_CLAIM_PATTERNS[5].finditer(reply):
        param_name = m.group(1)
        if param_name not in schema_keys and len(param_name) >= 3:
            reply = reply.replace(
                m.group(0),
                f'`{param_name}` [已剥离: 当前模板无此参数]',
            )

    return reply


# ── 各层占位符白名单 (解析后自检用, 按 domain 键控) ──
_DOMAIN_PLACEHOLDERS = {
    "pipeline": {
        "1": {"available_node_types"},
        "2": set(),  # 模型列表已移至按需注入 (CONDITION:model_list)
        "3": {"node_count", "edge_count", "edge_list", "selected_nodes", "execution_status", "truncation_notice", "instance_status"},
    },
    "creative": {
        "1": set(),  # Layer 1 纯静态, 无占位符
        "2": {"available_templates"},  # 模板列表常驻 (很小), 模型列表已移至按需注入
        "3": {"mode", "template_id", "template_name", "model_family", "param_count", "schema_summary", "values_summary", "instance_status"},
    },
}

# 旧名兼容 (pipeline 专属)
_LAYER_EXPECTED_PLACEHOLDERS = _DOMAIN_PLACEHOLDERS["pipeline"]

# 提取 {placeholder_name} 格式的占位符 (不含 {{ 转义)
_PLACEHOLDER_RE = re.compile(r'(?<!\{)\{([a-zA-Z_][a-zA-Z0-9_]*)\}(?!\})')
