"""漫画分格的安全档位表（SFW）。

只保留两类可公开分发的内容档位：

- ``safe``：常规叙事，衣着完整，无性暗示。
- ``sensitive``：允许用光线、构图、表情营造氛围，但角色始终衣着完整，
  不出现裸露、性行为或明确的性暗示。

档位、衣物、遮挡、裁切与画风由代码确定性拼进逐格提示词，避免模型自行加码。
"""

from typing import Dict, Any

# ── 衣物档（跨格连续性账本的核心）──────────────────────────────────────
CLOTHING_LEVELS: Dict[str, Dict[str, str]] = {
    "L0": {
        "cn": "完整",
        "en": "fully clothed, collar and hem intact",
        "note": "衣着完整、扣好，无滑落或暴露",
    },
    "L1": {
        "cn": "轻微动态",
        "en": "fully clothed, slight motion in clothes",
        "note": "衣着完整，仅因动作产生轻微褶皱或衣摆飘动，不暴露身体",
    },
}

# ── 公开内容档位 ───────────────────────────────────────────────────────
# nai_tags: 该档可用的安全 tag
# body:     画面主体描述
# occlusion: 构图控制（不靠暴露取景）
# crop:     取景/裁切
TIER_INFO: Dict[str, Dict[str, str]] = {
    "safe": {
        "cn": "安全",
        "en": "safe",
        "nai_tags": "safe",
        "body": "衣着完整，姿态自然，不强调身体曲线，不出现裸露或性暗示",
        "occlusion": "无需遮挡；画面以叙事、表情和场景为主",
        "crop": "中景、全景或常规近景，构图服务于叙事",
        "forbid": "不出现裸露、性行为、性暗示或刻意突出敏感部位",
    },
    "sensitive": {
        "cn": "氛围",
        "en": "sensitive",
        "nai_tags": "safe, cinematic lighting",
        "body": "衣着完整，仅通过光线、色彩、构图和表情营造情绪氛围，不出现裸露或性行为",
        "occlusion": "无需遮挡；用光影和构图控制画面重点",
        "crop": "中景或近景，避免以身体局部为画面主体",
        "forbid": "不出现裸露、性行为、明确性暗示或刻意突出敏感部位",
    },
}

# 由轻到重的公开档位顺序；越靠后氛围越强，但始终保持在 SFW 范围。
TIER_ORDER = ("safe", "sensitive")


def tier_info(tier: str) -> Dict[str, str]:
    """返回档位信息；未知档位按最安全的 ``safe`` 处理。"""
    return TIER_INFO.get((tier or "").strip().lower(), TIER_INFO["safe"])


def clothing_info(level: str) -> Dict[str, str]:
    """返回衣物完整度信息；未知等级按 ``L0`` 处理。"""
    return CLOTHING_LEVELS.get((level or "").strip().upper(), CLOTHING_LEVELS["L0"])


def tier_clause(tier: str, clothing_level: str = "") -> str:
    """给逐格叙事用的一句话：档位 + 衣物档（中文，写进叙事让 IR 带得走）。"""
    t = tier_info(tier)
    c = clothing_info(clothing_level)
    parts = [f"画面档位 {t['cn']}档（{t['body']}）"]
    if clothing_level:
        parts.append(f"衣物状态 {clothing_level} {c['cn']}（{c['note']}）")
    parts.append(f"构图控制：{t['occlusion']}")
    parts.append(f"取景：{t['crop']}")
    return "；".join(parts) + "。"


def style_clause(style_base: str) -> str:
    """画风基底句（逐格强制继承，整页同一画风）。"""
    s = (style_base or "").strip()
    return f"画风基底（整页统一，不许逐格换风格）：{s}。" if s else ""


def prompt_block(tier: str, clothing_level: str = "", style_base: str = "",
                 for_tags: bool = True) -> str:
    """给 family translator 用户提示词用的块（引擎能直接吃）。

    for_tags=False 时不给 tag 串（Tsubaki/Seedream 这类自然语言引擎明确
    反对 tag 堆，档位要用描述句写）。
    """
    t = tier_info(tier)
    c = clothing_info(clothing_level)
    lines = [
        f"## 本格内容档位（最高优先，不得自行加码）: {t['en']} / {t['cn']}",
        f"- 画面主体: {t['body']}",
    ]
    if for_tags:
        lines.append(f"- 安全 tag: {t['nai_tags']}")
    else:
        lines.append("- 档位写法: 用自然语言直写这一层（不要写 tag 串）")
    lines += [
        f"- 构图控制: {t['occlusion']}",
        f"- 取景/裁切: {t['crop']}",
        f"- 禁止: {t['forbid']}",
    ]
    if clothing_level:
        lines.append(f"- 衣物状态: {clothing_level} {c['cn']} — {c['en']}")
    if style_base:
        lines.append(f"- 画风（整页统一，逐格必须一致）: {style_base}")
    return "\n".join(lines)


def read_tier_from_ir(ir: Dict[str, Any]) -> Dict[str, str]:
    """从 IR meta 里读漫画档位约定（编排层写入）。

    约定键：meta.comic_tier / meta.comic_clothing_level / meta.comic_style_base
    —— 缺省时返回空串，调用方按“没有档位信息”处理（不臆造）。
    """
    meta = (ir or {}).get("meta") or {}
    return {
        "tier": str(meta.get("comic_tier") or ""),
        "clothing_level": str(meta.get("comic_clothing_level") or ""),
        "style_base": str(meta.get("comic_style_base") or ""),
    }


def apply_comic_meta(ir: Dict[str, Any], tier: str, clothing_level: str = "",
                      style_base: str = "") -> Dict[str, Any]:
    """把漫画档位写进 IR 的 meta 约定键（编排层在逐格结构化后调用）。"""
    if not isinstance(ir, dict):
        return ir
    meta = dict(ir.get("meta") or {})
    if tier:
        meta["comic_tier"] = tier
    if clothing_level:
        meta["comic_clothing_level"] = clothing_level
    if style_base:
        meta["comic_style_base"] = style_base
    ir["meta"] = meta
    return ir
