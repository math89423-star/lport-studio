"""槽位门框架: 意图检测 + 必填槽检查 + 确定性槽填充 — 从 chat_service.py 提取。

职责:
- 意图门控: 纯正则识别用户意图 (0-LLM 确定性)
- 槽位门: 必填槽检查, 缺槽 → 确定性 ::clarify, 跳过 LLM
- 槽填充: 从消息/上下文确定性推断 slot 值
- 联网开关: 读取 context.web_search_enabled flag
- 参数列举短路: 纯列举意图判定

依赖: text_utils._parse_json_field (无其他同包子模块依赖)
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field as dc_field
from typing import Dict, Any, List, Optional

from src.services.ai.copilot.text_utils import _parse_json_field


# ═══════════════════════════════════════════════════════════════════════════
# 意图门控 (0-LLM, 纯正则, 确定性)
# ═══════════════════════════════════════════════════════════════════════════
# 每条意图对应一个 CONDITION 块。判错代价低 (最多少注入一块,
# 用户追问时补上), 不值得为它引入一次 LLM 调用。

# 意图 → 条件块映射
_INTENT_TO_CONDITION: dict[str, str] = {
    "topology": "topology",
    "param_modify": "param_modify",
    "model_family": "model_family",
    "web_search": "web_search",
    "asset_recommend": "asset_rules",
    "generation_history": "generation_history",
    "model_list": "model_list",
    "template_switch": "template_switch",
    "param_knowledge": "param_knowledge",
    "prompt_craft": "prompt_craft",
    "image_task": "image_task",
}
# clarify 总是注入 (格式指令, 仅 195 token, 通用性强)
_ALWAYS_INJECT_CONDITIONS: set[str] = {"clarify", "ir_confirm"}

# 正则意图规则 (按优先级从高到低)
_INTENT_PATTERNS: list[tuple[str, re.Pattern]] = [
    ("topology", re.compile(
        r'加.*节点|添加.*节点|连[接到线]|删除.*节点|断点|设断点|取消断点|去掉.*节点|'
        r'接线|连线|断开|连接.*节点|节点.*连接|新增.*节点|连上|接上'
    )),
    ("generation_history", re.compile(
        r'之前生成|历史.*图|复原.*参数|对比.*调优|生图.*记录|上次.*参数|'
        r'上一张|以前.*生成|最近.*生成|历史记录|回顾.*图|查.*生成'
    )),
    ("template_switch", re.compile(
        r'切换.*模[板版]|模[板版].*切换|换.*模[板版]|模[板版].*换|'
        r'改.*模[板版]|模[板版].*改|'
        r'用.*模[板版]|选择.*模[板版]|加载.*模[板版]|'
        r'模[板版].*[有几哪些多少]|[有几哪些多少].*模[板版]|列出.*模[板版]|可用模[板版]|模[板版].*列表|'
        r'切换(?!.*模型)'
    )),
    ("param_modify", re.compile(
        r'修改参数|修改\s*$|修改.{0,2}(?:一下|看看|瞧瞧)|'
        r'改.*参数|调整.*参数|设置.*参数|改成|换成|设为|调到|调整|'
        r'把.*[改调换]|调高|调低|增加.*步数|减少.*步数'
    )),
    ("model_family", re.compile(
        r'画师|模型族|@[a-zA-Z]|Pony.*模型|Anima.*模型|Anima|Pony|'
        r'Illustrious|NoobAI|SDXL|SD1\.?5|Flux|Animagine'
    )),
    ("asset_recommend", re.compile(
        r'推荐.*模型|换.*模型|适合.*模型|用什么模型|哪个模型|VAE|搭配|兼容|'
        r'checkpoint.*推荐|LoRA.*推荐|推荐.*checkpoint|推荐.*LoRA|'
        r'模型.*组合|组合.*模型|有没有.*适合|帮我选|帮我找.*模型|'
        r'换.*checkpoint|换.*LoRA|换个|找个|找一个|推荐|求推荐'
    )),
    ("web_search", re.compile(
        r'联网|搜索|查.*最新|找.*模型|社区.*实践|Civitai|HuggingFace|'
        r'Hugging[ -]?Face|HF model|查一下|帮我查|搜一下'
    )),
    ("prompt_craft", re.compile(
        r'提示词.*写|给.*提示词|要.*提示词|怎么写.*提示|提示词.*格式|提示词.*结构|换装|换衣服|换背景|换姿态|换表情|'
        r'改.*prompt|修改.*提示|加.*光影|加.*构图|加.*色彩|风格.*转换|转绘|'
        r'负向词|负面.*提示|过饱和|画面.*太|颜色.*太|'
        r'光影.*怎么|构图.*怎么|强调.*光影|强调.*构图|色彩.*搭配|配色|'
        r'权重|强调|emphasis|'
        r'Anima.*提示|Pony.*提示|SDXL.*提示|Illustrious.*提示|Flux.*提示|'
        r'画师.*搭配|混搭|融合.*风格|风格.*融合|'
        r'赛璐璐|水彩|厚涂|线稿|视觉小说|动画截图|轻小说|'
        r'多角色.*prompt|区域.*提示|regional|'
        r'采样器|调度器|CFG|步数|Steps|分辨率|宽高|排错'
    )),
    ("param_knowledge", re.compile(
        r'采样器|调度器|CFG|步数|Steps|分辨率|宽高|VAE|CLIP.*[Ss]kip|'
        r'Hires.*[Ff]ix|高清修复|放大算法|降噪|'
        r'推荐.*参数|用什么.*采样|怎么.*设置|参数.*推荐|'
        r'崩图|模糊.*修|手.*畸形|颜色.*不对|过饱和|伪影|'
        r'Anima.*参数|Pony.*参数|Animagine.*参数|Illustrious.*参数|NoobAI.*参数|'
        r'二次元.*参数'
    )),
    ("image_task", re.compile(
        r'图片|图像|参考图|参照|垫图|底图|重绘|改图|以图生图|图生图|'
        r'原图|这张图|那张图|此图|附图|上传.*图|'
        r'img2img|reference image|edit.*image|redraw|inpaint'
    )),
]


def _detect_intents(user_message: str) -> set[str]:
    """从用户消息中检测意图 (0-LLM, 纯正则, 确定性)。

    返回意图集合，每个意图对应一个 CONDITION 块。
    如果消息中提及任何模型相关内容，自动触发 model_list 注入。
    clarify 始终注入。
    """
    intents: set[str] = set()

    for intent_name, pattern in _INTENT_PATTERNS:
        if pattern.search(user_message):
            intents.add(intent_name)

    # template_switch 暗示需要修改参数。不自动注入 model_list:
    # agent 需要模型信息时可调 list_available_models 工具, 不提前注入避免
    # 将 checkpoint 名称误作模板名称 (模版 ≠ 模型)
    # 同时抑制 model_family: 用户谈"模版"时注入模型族全表会混淆
    if "template_switch" in intents:
        intents.add("param_modify")
        intents.discard("model_family")

    # model_list: 当任何模型相关意图触发时也注入模型列表
    if intents & {"asset_recommend", "model_family"}:
        intents.add("model_list")

    # 消息中提模型/checkpoint/LoRA/VAE/资产 → 注入模型列表
    if re.search(r'模型|checkpoint|LoRA|VAE|资产库|可用模型', user_message):
        intents.add("model_list")

    # clarify 始终注入 (格式指令, 195 token, 不会显著影响窗口)
    intents.add("clarify")

    return intents


# ═══════════════════════════════════════════════════════════════════════════
# 槽位门框架 (阶段一 S1, 0-LLM 确定性)
# ═══════════════════════════════════════════════════════════════════════════
# 在 LLM 调用前检查必填槽, 缺槽 → 确定性生成 ::clarify, 完全不经过 LLM。
# 这是管线图前置门的 ④ 槽位门。


@dataclass
class SlotCheckResult:
    """槽位检查结果"""
    task: str                        # 任务类型 key
    is_complete: bool                # 所有必填槽已满足
    filled: dict[str, str] = dc_field(default_factory=dict)  # 已填槽 {slot: value}
    missing: dict[str, str] = dc_field(default_factory=dict)  # 缺槽 {slot: reason}
    clarify_candidates: dict[str, list[str]] = dc_field(default_factory=dict)
    # 缺槽的可填充候选 {slot: [candidate1, candidate2, ...]}


# ── 必填槽表 (声明式, 写死不动) ──
# 每个任务: trigger (意图名), slots (必填槽名), slot_fillers (确定性填充函数名)
_SLOT_TABLE: dict[str, dict] = {
    "prompt_writing": {
        "trigger_intents": {"model_family"},
        "slots": {
            "model_family": "模型族 — 决定提示词格式 (Anima/Pony/SDXL/Illustrious/Animagine)",
            "character": "角色 — 生成提示词的目标角色",
            "artist": "画师 — 风格锚定, 或用户显式说'不要画师'",
        },
        # 满足条件: 至少满足 2/3 (model_family + 至少一个创作要素)
        "min_slots": 2,
    },
    "param_modify": {
        "trigger_intents": {"param_modify"},
        "slots": {
            "target_param": "目标参数 — 要修改哪个参数",
            "target_value": "目标值 — 改成什么值",
        },
        "min_slots": 2,  # 参数 + 值都需明确
    },
    "model_switch": {
        "trigger_intents": {"template_switch", "asset_recommend"},
        "slots": {
            "target": "目标模型/模板 — 要换成哪个",
        },
        "min_slots": 1,
    },
}

# 写提示词触发词 (补 model_family 意图正则漏掉的 "帮我写/生成/创作" 场景)
_PROMPT_WRITING_RE = re.compile(
    r'写.*提示词|生成.*提示词|提示词.*写|帮我写|帮.*写.*提示|'
    r'创作.*提示词|写.*prompt|生成.*prompt'
)

# 参数修改但值槽空 — 触发词: 只说改什么但不说改成什么
_PARAM_MODIFY_VAGUE_RE = re.compile(
    r'(?:改|调|换|设置|修改|调整|更换).*(?:一下|看看|瞧瞧)'
    r'|(?:改|调|换|设置|修改|调整|更换)\s*$'
    r'|把.*[改调换]\s*$'
)

# 换模型但目标空 — 触发词: 有明确切换动作词, 但没说换成什么
# 注意: 不含推荐/查询类措辞 (推荐/找个/有没有/适合) — 这些交给 LLM 处理。
# 不含列举类措辞 (查/列/看/有哪些) — 已由 _is_pure_template_or_model_listing 放行。
_MODEL_SWITCH_VAGUE_RE = re.compile(
    r'(?:换|切换|改|更换).{0,10}(?:模型|checkpoint|LoRA|模[板版])(?!.*[是为到改成])'
)


def _check_required_slots(
    message: str,
    context: dict[str, Any],
    domain: str,
    intents: set[str],
) -> Optional[SlotCheckResult]:
    """检查必填槽: 缺槽时返回 SlotCheckResult(is_complete=False),
    槽全满足时返回 None (= 放行到 LLM)。

    确定性: 0-LLM, 纯规则。不确时保守放行 (宁可漏网不可误拦)。
    """
    # ── 判定触发哪个任务 (按优先级: 先检查具体操作, 再检查创作意图) ──
    triggered_task = None

    # 纯模板/模型列举 → 放行到 LLM, 不触发槽位门 (防御纵深)
    if _is_pure_template_or_model_listing(message):
        return None

    # 换模型: 有明确切换动作词 + 目标模糊 → model_switch
    # 仅当 _MODEL_SWITCH_VAGUE_RE 命中时才触发: 必须有 换/切换/改/更换 + 模型/模版,
    # 且没有目标指示词 (到/成/为/是/改)。推荐/查询类措辞不触发, 交给 LLM。
    if ("template_switch" in intents or "asset_recommend" in intents) and _MODEL_SWITCH_VAGUE_RE.search(message):
        triggered_task = "model_switch"
    # 改参数: param_modify 意图 + 值模糊
    elif "param_modify" in intents and _PARAM_MODIFY_VAGUE_RE.search(message):
        triggered_task = "param_modify"
    # 写提示词: 显式写提示词语音 OR (model_family 意图 + 创作信号)
    elif _PROMPT_WRITING_RE.search(message) or (
        "model_family" in intents and _has_creative_signal(message)
    ):
        triggered_task = "prompt_writing"

    if not triggered_task:
        return None  # 不触发任何槽检查, 放行

    task_def = _SLOT_TABLE[triggered_task]
    required_slots = task_def["slots"]
    min_slots = task_def.get("min_slots", len(required_slots))

    filled: dict[str, str] = {}
    missing: dict[str, str] = {}
    candidates: dict[str, list[str]] = {}

    for slot_name, slot_desc in required_slots.items():
        is_filled, value, miss_desc, cands = _try_fill_slot(
            slot_name, slot_desc, message, context, domain,
        )
        if is_filled:
            filled[slot_name] = value
        else:
            missing[slot_name] = miss_desc
            if cands:
                candidates[slot_name] = cands

    # 满足 min_slots → 放行
    if len(filled) >= min_slots:
        return None

    return SlotCheckResult(
        task=triggered_task,
        is_complete=False,
        filled=filled,
        missing=missing,
        clarify_candidates=candidates,
    )


def _try_fill_slot(
    slot_name: str,
    slot_desc: str,
    message: str,
    context: dict[str, Any],
    domain: str,
) -> tuple[bool, str, str, list[str]]:
    """尝试填充单个槽位 — 从 _check_required_slots 提取以降低嵌套。

    Returns:
        (is_filled, value, missing_desc, candidates)
    """
    filler = _SLOT_FILLERS.get(slot_name)
    if filler is None:
        filled_val = _infer_slot_from_context(slot_name, message, context)
        if filled_val:
            return (True, filled_val, "", [])
        return (False, "", slot_desc, [])

    fill_result = filler(message, context, domain)
    if fill_result.is_filled:
        return (True, fill_result.value, "", [])
    if fill_result.candidates:
        return (False, "", slot_desc, fill_result.candidates)
    return (False, "", slot_desc, [])


@dataclass
class _SlotFillResult:
    """单个槽填充结果"""
    is_filled: bool
    value: str = ""
    candidates: list[str] = dc_field(default_factory=list)


def _has_explicit_target(message: str) -> bool:
    """检查消息是否含明确目标 (模型名/模板名/参数名+值)。"""
    # 有引号包起来的名词 → 可能是具体名字
    if re.search(r'[""][^""]{2,30}[""]', message):
        return True
    if re.search(r'《[^》]{2,30}》', message):
        return True
    # 列举关键词: "比如/例如/像是" → 用户在举例, 有方向
    if re.search(r'比如|例如|像是|具体.*是|就是', message):
        return True
    return False


def _has_creative_signal(message: str) -> bool:
    """检查消息是否有创作/写提示词信号 (不只是提及模型族名)。

    防止 "换成 Anima 模型" 被误判为 prompt_writing — 提及族名 ≠ 要写提示词。
    """
    return bool(
        re.search(r'写|生成|创作|画|出图|生图|提示词|prompt|帮我', message) and
        not re.search(r'换.*模型|切换.*模型|换成|切换到', message)
    )


# ── 槽填充器注册表 ──
# 每个 filler: (message, context, domain) -> _SlotFillResult

def _fill_model_family(message: str, context: dict[str, Any], domain: str) -> _SlotFillResult:
    """填充 model_family 槽: 从模板名或用户消息推断模型族。"""
    template_name = context.get("template_name", "")
    # 从模板名推断
    family_hints = {
        "anima": "Anima",
        "pony": "Pony",
        "sdxl": "SDXL",
        "illustrious": "Illustrious",
        "noobai": "NoobAI",
        "animagine": "Animagine",
        "flux": "Flux",
    }
    for hint, family in family_hints.items():
        if hint in template_name.lower():
            return _SlotFillResult(is_filled=True, value=family)

    # 从用户消息推断
    for hint, family in family_hints.items():
        if hint in message.lower():
            return _SlotFillResult(is_filled=True, value=family)

    # 不确定 — 给候选列表 (常见族)
    return _SlotFillResult(
        is_filled=False,
        candidates=["Anima", "SDXL / Illustrious", "Pony", "Animagine"],
    )


def _fill_character(message: str, context: dict[str, Any], domain: str) -> _SlotFillResult:
    """填充 character 槽: 从用户消息或当前参数中推断角色。"""
    # 从 values_summary 的 prompt 字段提取角色线索
    values_raw = context.get("values_summary", "")
    char_names: list[str] = []

    if values_raw and values_raw != "无":
        try:
            values_dict = _parse_json_field(values_raw)
            prompt = values_dict.get("prompt", "") or values_dict.get("positive_prompt", "")
            if prompt:
                # 简单提取: prompt 中的中文名或英文标签
                cn_matches = re.findall(r'[一-鿿]{2,4}', prompt)
                char_names.extend(cn_matches[:3])
        except (json.JSONDecodeError, TypeError):
            pass

    # 从用户消息提取角色名 (引用或括号中的)
    quoted = re.findall(r'[""]([^""]{1,20})[""]', message)
    char_names.extend(quoted)

    if char_names:
        return _SlotFillResult(is_filled=True, value=char_names[0])

    # 无角色信息 — 不能填, 但也不给候选 (角色候选需查库, 留给 LLM)
    return _SlotFillResult(is_filled=False)


def _fill_artist(message: str, context: dict[str, Any], domain: str) -> _SlotFillResult:
    """填充 artist 槽: 从用户消息推断画师。"""
    # 显式拒绝
    if re.search(r'不要画师|不加画师|没有画师|不需要画师|免画师|无画师', message):
        return _SlotFillResult(is_filled=True, value="无画师 (用户指定)")

    # @画师名 模式 (用户可能已经指定)
    at_match = re.search(r'@([a-zA-Z_][a-zA-Z0-9_ ]{1,30})', message)
    if at_match:
        return _SlotFillResult(is_filled=True, value=at_match.group(1))

    # by 画师名 模式
    by_match = re.search(r'by\s+([a-zA-Z_][a-zA-Z0-9_ ]{1,30})', message, re.IGNORECASE)
    if by_match:
        return _SlotFillResult(is_filled=True, value=by_match.group(1))

    # 不确定
    return _SlotFillResult(is_filled=False)


def _fill_target_param(message: str, context: dict[str, Any], domain: str) -> _SlotFillResult:
    """填充 target_param 槽: 从消息提取参数名。"""
    # 常见参数名的中文/英文引用
    param_hints = {
        "cfg": ["cfg", "CFG", "引导强度", "CFG Scale"],
        "steps": ["步数", "steps", "采样步数"],
        "sampler_name": ["采样器", "sampler", "调度器", "scheduler"],
        "width": ["宽度", "宽", "width"],
        "height": ["高度", "高", "height"],
        "seed": ["种子", "seed"],
        "denoising": ["降噪", "denoising", "降噪强度"],
        "batch_size": ["批次", "batch", "批量"],
        "clip_skip": ["clip skip", "clip_skip", "CLIP"],
    }

    for key, hints in param_hints.items():
        for hint in hints:
            if hint.lower() in message.lower():
                return _SlotFillResult(is_filled=True, value=key)

    return _SlotFillResult(is_filled=False)


def _fill_target_value(message: str, context: dict[str, Any], domain: str) -> _SlotFillResult:
    """填充 target_value 槽: 从消息提取目标值。"""
    # 数值: "改成 30", "设为 7.5"
    num_match = re.search(
        r'(?:改成|换成|设为|调到|调整为?|改为|修改为?|设置为?|调整到)\s*(\d+\.?\d*)',
        message,
    )
    if num_match:
        return _SlotFillResult(is_filled=True, value=num_match.group(1))

    # 枚举值: "换成 Euler a", "改为 DPM++"
    enum_match = re.search(
        r'(?:改成|换成|设为|调到|调整为?|改为|修改为?|设置为?|调整到)\s*([A-Za-z][A-Za-z0-9_ +]{2,30})',
        message,
    )
    if enum_match:
        return _SlotFillResult(is_filled=True, value=enum_match.group(1).strip())

    return _SlotFillResult(is_filled=False)


def _fill_target(message: str, context: dict[str, Any], domain: str) -> _SlotFillResult:
    """填充 target 槽 (模型/模板切换): 从消息提取目标名。"""
    # 引号中的名称
    quoted = re.findall(r'[""]([^""]{2,40})[""]', message)
    if quoted:
        return _SlotFillResult(is_filled=True, value=quoted[0])

    # 《》中的名称
    bracketed = re.findall(r'《([^》]{2,40})》', message)
    if bracketed:
        return _SlotFillResult(is_filled=True, value=bracketed[0])

    # "换成 X" / "切换到 X" 后面跟着的名词
    switch_match = re.search(
        r'(?:换成|切换到|切换成|改为|改成|更换为)\s*([A-Za-z一-鿿][A-Za-z0-9_一-鿿 ]{1,40})',
        message,
    )
    if switch_match:
        return _SlotFillResult(is_filled=True, value=switch_match.group(1).strip())

    return _SlotFillResult(is_filled=False)


def _infer_slot_from_context(slot_name: str, message: str, context: dict[str, Any]) -> Optional[str]:
    """通用槽推断: 从上下文兜底。"""
    # model_family: 检查 template_name
    if slot_name == "model_family":
        template = context.get("template_name", "").lower()
        for hint, family in [("anima", "Anima"), ("pony", "Pony"), ("sdxl", "SDXL"),
                              ("illustrious", "Illustrious"), ("noobai", "NoobAI"),
                              ("animagine", "Animagine"), ("flux", "Flux")]:
            if hint in template:
                return family
    return None


_SLOT_FILLERS: dict[str, Any] = {
    "model_family": _fill_model_family,
    "character": _fill_character,
    "artist": _fill_artist,
    "target_param": _fill_target_param,
    "target_value": _fill_target_value,
    "target": _fill_target,
}


def _render_slot_clarify(result: SlotCheckResult) -> str:
    """从 SlotCheckResult 确定性生成 ::clarify 回复 — 0-LLM。

    候选从确定性数据填充 (schema range/options, 画师 top N, 模型族列表)。
    缺候选时给开放式提示, 不编造。
    """
    if result.task == "prompt_writing":
        return _render_prompt_writing_clarify(result)
    elif result.task == "param_modify":
        return _render_param_modify_clarify(result)
    elif result.task == "model_switch":
        return _render_model_switch_clarify(result)
    return ""


def _render_prompt_writing_clarify(result: SlotCheckResult) -> str:
    """生成 prompt_writing 任务的 ::clarify 回复。"""
    lines: list[str] = ["生成提示词前需要确认以下信息：", ""]

    if "model_family" in result.missing:
        candidates = result.clarify_candidates.get("model_family", [])
        if candidates:
            lines.append("**模型族** (决定提示词格式):")
            for c in candidates:
                lines.append(f"- {c}")
        else:
            lines.append(
                "**模型族**: 请告知目标模型族 "
                "(Anima / Pony / SDXL / Illustrious / Animagine)"
            )

    if "character" in result.missing:
        lines.append("**角色**: 请告知要生成哪个角色的提示词")

    if "artist" in result.missing:
        lines.append(
            "**画师**: 请指定画师风格 "
            "(如 `@kantoku` / `by kantoku` / 裸名 `kantoku`), 或说\"不要画师\""
        )

    lines.append("")
    lines.append("::clarify")
    if "model_family" in result.clarify_candidates:
        for c in result.clarify_candidates["model_family"][:3]:
            lines.append(f"- 使用 {c} 模型族")
    if "artist" in result.missing and "model_family" in result.filled:
        lines.append("- 不加画师 (仅角色+质量词)")
    lines.append("::end")

    return "\n".join(lines)


def _render_param_modify_clarify(result: SlotCheckResult) -> str:
    """生成 param_modify 任务的 ::clarify 回复。"""
    lines: list[str] = []

    if "target_param" in result.missing:
        lines.extend([
            "请告知要修改哪个参数，例如：",
            "",
            "::clarify",
            "- 修改 CFG (引导强度)",
            "- 修改步数 (steps)",
            "- 修改采样器 (sampler)",
            "- 修改尺寸 (width/height)",
            "::end",
        ])
    elif "target_value" in result.missing and "target_param" in result.filled:
        param = result.filled["target_param"]
        lines.append(f"请告知要将 `{param}` 调整为什么值。")
        lines.append("")
        options_hint = _get_param_options(param)
        if options_hint:
            lines.append(options_hint)
        lines.append("")
        lines.append("::clarify")
        lines.append("- 使用默认值")
        lines.append("- 稍后再说")
        lines.append("::end")
    else:
        lines.append("请确认你要修改的参数和目标值。")

    return "\n".join(lines)


def _render_model_switch_clarify(result: SlotCheckResult) -> str:
    """生成 model_switch 任务的 ::clarify 回复。"""
    return "\n".join([
        "请告知要切换到哪个模型/模板。",
        "",
        "::clarify",
        "- 列出可用模型",
        "- 列出可用模板",
        "::end",
    ])


def _get_param_options(param_key: str) -> Optional[str]:
    """从参数定义获取可选值/范围提示 — 确定性, 不调 LLM。"""
    hints = {
        "cfg": "CFG 通常范围 1~30, 常用值 4~9 (Anima 族 4~7, SDXL 族 7~9)",
        "steps": "步数通常 20~50, 常用值 20~30",
        "sampler_name": "常用采样器: Euler a, DPM++ 2M Karras, UniPC, DDIM",
        "width": "宽度通常 512~2048, 需为 64 的整数倍",
        "height": "高度通常 512~2048, 需为 64 的整数倍",
        "seed": "种子: -1 (随机) 或任意正整数",
        "denoising": "降噪强度 0.0~1.0, 图生图常用 0.5~0.8",
        "batch_size": "批量大小通常 1~8",
        "clip_skip": "CLIP skip 通常 1~3",
    }
    return hints.get(param_key)


# ═══════════════════════════════════════════════════════════════════════════
# 联网开关 (阶段一 S2)
# ═══════════════════════════════════════════════════════════════════════════
# 类比 DeepSeek 网页版的联网检索按钮: 用户通过前端开关控制, 后端只读 context flag。
# 默认关闭 (本地优先)。开启时 web_search 工具可用, 关闭时物理摘除。

# 当 web_search 不可用时注入的系统提示
_WEB_SEARCH_DISABLED_NOTE: str = (
    "[联网限制] 本轮未启用联网搜索 (web_search 工具不可用)。"
    "如果本地工具 (lookup_character / search_artists / search_danbooru_tags 等)"
    "查询后未找到用户需要的信息，请在回复中明确告知用户："
    "\"本地未找到相关信息。请开启联网搜索按钮后重试。\""
    "—— 不要假装本地已查到，不要凭记忆编造。"
)


# ── 联网搜索意图自动检测 ──
# 0-LLM 纯正则, 保守策略: 只匹配显式搜索请求词,
# 避免对普通知识问答 ("你知道XXX吗") 误触发。
_WEB_SEARCH_TRIGGERS: re.Pattern = re.compile(
    r'搜索|搜一下|搜一搜|搜搜|帮我搜|上网搜|联网搜|网上搜|'
    r'搜个|搜点|搜下|帮忙搜|'
    r'上网查|联网查|网上查|帮我查|帮我查查|查一下|帮查|'
    r'上网找|网上找|在线搜|在线查|'
    r'帮我搜一下|帮我查一下|帮我找一下|'
    r'找找|看看'
)


def _detect_web_search_intent(message: str) -> bool:
    """检测用户消息中是否包含显式联网搜索意图 (0-LLM, 纯正则)。

    只匹配明确的搜索请求词, 不匹配普通知识问答。
    误判代价低: 最多触发一次本地→联网的两轮调度。
    """
    if not message:
        return False
    return bool(_WEB_SEARCH_TRIGGERS.search(message))


def _web_search_allowed(context: dict[str, Any]) -> bool:
    """联网开关: 读取前端传入的 web_search_enabled flag。

    context.web_search_enabled:
        True  — 用户开启了联网按钮, web_search 工具可用
        False — 默认, 本地优先, web_search 物理摘除

    注意: 意图自动检测不在此处处理, 由 chat_service 的两轮调度负责。
    """
    return bool(context.get("web_search_enabled", False))


# ═══════════════════════════════════════════════════════════════════════════
# 纯参数列举短路: 意图判定 + 确定性渲染器
# ═══════════════════════════════════════════════════════════════════════════

# 推理/建议/修改触发词: 命中任一 → 判定为"含推理诉求", 不短路
_REASONING_TRIGGERS: re.Pattern = re.compile(
    r'哪个|为什么|怎么|如何|影响|建议|推荐|'
    r'改|调|换|选|比较|对比|区别|最好|更快|'
    r'质量|速度|效果|优化|提升|降低|减少|增加'
)

# 纯列举触发词: 必须命中至少一个
_LISTING_TRIGGERS: re.Pattern = re.compile(
    r'讲解.*参数|列出.*参数|查看.*参数|有哪些.*参数|'
    r'参数.*列表|参数.*说明|介绍.*参数|展示.*参数|'
    r'列.*参数|看.*参数|参数.*有哪些|有哪些参数|'
    r'当前.*参数|参数单.*讲解|讲解.*参数单|'
    r'都有.*参数|参数.*介绍|'
    r'帮我.*讲解|帮我.*看.*参数|帮我.*列出'
)


def _is_pure_param_listing(message: str) -> bool:
    """纯参数列举意图判定 — 保守正则, 不确定一律返回 False。

    命中条件 (必须同时满足):
      1. 消息含参数列举触发词
      2. 消息不含推理/建议/修改触发词

    返回 False = 走原 LLM 路径 (fall-through 安全)。
    """
    if not message or not message.strip():
        return False
    msg = message.strip()

    # 必须命中列举触发词
    if not _LISTING_TRIGGERS.search(msg):
        return False

    # 不得含推理/建议触发词
    if _REASONING_TRIGGERS.search(msg):
        return False

    return True


# ═══════════════════════════════════════════════════════════════════════════
# 纯模板/模型列举检测 — 防止 slot gate 误拦 "查模版" 类请求
# ═══════════════════════════════════════════════════════════════════════════
# 用户问 "有哪些模板" / "查一下模版" / "列出可用模版" →
# 这是纯信息查询, 不是切换操作, 应放行到 LLM 调 list_available_templates 工具。

_TEMPLATE_LISTING_RE: re.Pattern = re.compile(
    r'(?:查|列|看|显示|展示|列出|浏览|瞧瞧|看看|找找|找一下).{0,6}模[板版]|'
    r'模[板版].{0,4}(?:列表|有哪些|是什么|多少|介绍|说明|怎么样)|'
    r'有哪些.{0,4}模[板版]|'
    r'可用.{0,4}模[板版]|'
    r'什么.{0,4}模[板版]|'
    r'哪个.{0,4}模[板版]|'
    r'多少个.{0,4}模[板版]'
)

# 纯模型列举 (不含 "换/切/改" 动作词)
_MODEL_LISTING_RE: re.Pattern = re.compile(
    r'(?:查|列|看|显示|展示|列出|浏览|瞧瞧|看看|找找|找一下).{0,6}(?:模型|checkpoint|LoRA|VAE)|'
    r'(?:模型|checkpoint).{0,4}(?:列表|有哪些|是什么|多少|介绍|说明|怎么样)|'
    r'有哪些.{0,4}(?:模型|checkpoint|LoRA)|'
    r'可用.{0,4}(?:模型|checkpoint|LoRA)'
)

# 纯参数列举扩展 — 含 "查模版参数" / "模版有哪些参数" 等
_TEMPLATE_PARAM_LISTING_RE: re.Pattern = re.compile(
    r'模[板版].{0,4}参数|'
    r'查.{0,4}(?:模[板版]|模型).{0,4}参数|'
    r'参数.{0,4}模[板版]'
)


def _is_pure_template_or_model_listing(message: str) -> bool:
    """纯模板/模型列举意图检测。

    用户问 "有哪些模板" / "查一下模版" / "模板列表" / "可用模型" →
    放行到 LLM 调 list_available_templates / list_available_models。
    不触发 model_switch 槽位门。

    保守策略: 仅当消息同时满足以下条件才判定为纯列举:
      1. 命中模板/模型列举触发词
      2. 不含切换动作词 (换/切换/改成/换成/更换)
      3. 不含推理诉求
    """
    if not message or not message.strip():
        return False
    msg = message.strip()

    # 必须命中列举触发词
    hit = (
        _TEMPLATE_LISTING_RE.search(msg) or
        _MODEL_LISTING_RE.search(msg) or
        _TEMPLATE_PARAM_LISTING_RE.search(msg)
    )
    if not hit:
        return False

    # 含切换动作词 → 不是纯列举, 走槽位门
    if re.search(r'换|切换|改成|换成|更换|改为|设为|调到|修改', msg):
        return False

    # 含推理诉求 → 不是纯列举
    if _REASONING_TRIGGERS.search(msg):
        return False

    return True


# ═══════════════════════════════════════════════════════════════════════════
# 8B 逐意图工具子集 (Red Hat allowed_tools 模式)
# ═══════════════════════════════════════════════════════════════════════════
# 行业依据: Red Hat Small Prompt — 按状态限定 allowed_tools, 减少选择噪音;
#           LangGraph — 不同 state 暴露不同工具子集.
# 8B 在 22→11 精简后仍对所有消息暴露全部 11 工具, 创作构思时仍能误调
# list_available_models/lookup_param_knowledge 等无关工具.
# 此映射按检测到的意图裁剪工具暴露, 无匹配意图时回退到域默认子集.

# 逐意图工具子集 (意图名 → 允许的工具名)
_LITE_INTENT_TOOL_SUBSETS: dict[str, set[str]] = {
    "template_switch": {"list_available_templates"},
    "model_list": {"list_available_models", "web_search", "fetch_webpage"},
    "asset_recommend": {"list_available_models", "web_search", "fetch_webpage"},
    "model_family": {"list_available_models", "web_search", "fetch_webpage"},
    "param_modify": {"lookup_param_knowledge", "web_search", "fetch_webpage"},
    "param_knowledge": {"lookup_param_knowledge", "web_search", "fetch_webpage"},
    "prompt_craft": {
        "search_danbooru_tags", "lookup_tag_info",
        "lookup_character", "search_franchise",
        "web_search", "fetch_webpage",
    },
    "web_search": {"web_search", "fetch_webpage"},
    # generation_history: 8B 已移除 query_generation_history, 空集 = 无专用工具
    "generation_history": set(),
    # topology: pipeline 域专属, 不在 creative/query 工具集中
    "topology": {"get_canvas_state", "web_search", "fetch_webpage"},
}

# 域默认工具子集 (无明确意图匹配时的回退)
_DEFAULT_CREATIVE_LITE_TOOLS: set[str] = {
    "lookup_character", "search_franchise",
    "search_artists", "get_artist_info",
    "search_danbooru_tags", "lookup_tag_info",
    "web_search", "fetch_webpage",
}

_DEFAULT_PIPELINE_LITE_TOOLS: set[str] = {
    "lookup_character", "search_franchise",
    "search_artists", "get_artist_info",
    "search_danbooru_tags", "lookup_tag_info",
    "get_canvas_state", "web_search", "fetch_webpage",
}

_DEFAULT_QUERY_LITE_TOOLS: set[str] = {
    "web_search", "fetch_webpage",
    "search_danbooru_tags", "lookup_tag_info",
    "search_all_danbooru_tags",
    "search_artists", "get_artist_info",
    "lookup_character", "search_franchise",
    "verify_tag",
}

_DEFAULT_LITE_TOOLS_BY_DOMAIN: dict[str, set[str]] = {
    "creative": _DEFAULT_CREATIVE_LITE_TOOLS,
    "pipeline": _DEFAULT_PIPELINE_LITE_TOOLS,
    "query": _DEFAULT_QUERY_LITE_TOOLS,
}


def _filter_tools_by_intent(tools: list, message: str, domain: str, ir_confirm_granted: bool = False) -> list:
    """按检测到的意图裁剪 8B 工具集 (Red Hat allowed_tools 模式).

    流程:
      1. _detect_intents(message) → 意图集合
      2. 每个意图查 _LITE_INTENT_TOOL_SUBSETS → 工具子集
      3. 所有子集取并集
      4. 无匹配意图 → 用域默认子集 (_DEFAULT_LITE_TOOLS_BY_DOMAIN)
      5. 过滤 tools, 仅保留子集中的工具

    Args:
        tools: 当前有效工具列表 (已经过 _adapt_tools_for_lite 过滤)
        message: 用户原始消息
        domain: 域标识 ("creative" / "pipeline" / "query")
        ir_confirm_granted: /draw 命令已显式授权 → 不过滤, 返回全部 tools

    Returns:
        按意图裁剪后的工具列表
    """
    if not tools or not message:
        return tools

    # /draw 命令已显式授权 — 意图明确, 不裁剪工具
    if ir_confirm_granted:
        return tools

    intents = _detect_intents(message)
    # 移除始终注入的非业务意图 (clarify, ir_confirm 无对应工具子集)
    intents.discard("clarify")
    intents.discard("ir_confirm")

    # 收集所有匹配意图的工具子集并集
    allowed_names: set[str] = set()
    for intent in intents:
        subset = _LITE_INTENT_TOOL_SUBSETS.get(intent)
        if subset is not None:
            allowed_names.update(subset)

    # 无匹配意图 → 回退到域默认子集
    if not allowed_names:
        domain_base = domain.replace("_lite", "")
        allowed_names = _DEFAULT_LITE_TOOLS_BY_DOMAIN.get(
            domain_base, _DEFAULT_CREATIVE_LITE_TOOLS
        )

    # 过滤
    return [t for t in tools if getattr(t, "name", "?") in allowed_names]
