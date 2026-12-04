"""资产元数据自动推断 — 从文件名提取 architecture_family / semantic_role 等关键字段。

纯本地正则 + 关键词匹配, 不调用外部 API (遵守第 2 层"禁止外部集成"裁定)。

使用场景: 新用户导入未打标模型 → 一键"自动补全元数据" → 建议的 AssetCard → 用户确认。
"""

from __future__ import annotations

import re
from typing import Optional

# ── 架构族关键词 ──
# 按优先级排序: 更具体的匹配在前
_ARCH_PATTERNS: list[tuple[str, re.Pattern]] = [
    # Flux 2.x
    ("flux2_dev", re.compile(r"flux[._\-\s]*2[._\-\s]*(dev|developer)", re.I)),
    ("flux2_pro", re.compile(r"flux[._\-\s]*2[._\-\s]*(pro|professional)", re.I)),
    ("flux2_klein_9b", re.compile(r"flux[._\-\s]*2[._\-\s]*klein[._\-\s]*9b", re.I)),
    ("flux2_klein_4b", re.compile(r"flux[._\-\s]*2[._\-\s]*klein[._\-\s]*4b", re.I)),
    ("flux2_flex", re.compile(r"flux[._\-\s]*2[._\-\s]*flex", re.I)),
    ("flux2_max", re.compile(r"flux[._\-\s]*2[._\-\s]*max", re.I)),
    # Flux 1.x
    ("flux1_dev", re.compile(r"flux[._\-\s]*(1[._\-\s]*)?dev", re.I)),
    ("flux1_schnell", re.compile(r"flux[._\-\s]*(1[._\-\s]*)?schnell", re.I)),
    ("flux1_fill", re.compile(r"flux[._\-\s]*(1[._\-\s]*)?fill", re.I)),
    ("flux1_redux", re.compile(r"flux[._\-\s]*(1[._\-\s]*)?redux", re.I)),
    ("flux1_canny_depth", re.compile(r"flux[._\-\s]*(1[._\-\s]*)?(canny|depth)", re.I)),
    ("flux1_kontext", re.compile(r"flux[._\-\s]*(1[._\-\s]*)?(kontext|context)", re.I)),
    ("flux1_pro", re.compile(r"flux[._\-\s]*pro", re.I)),
    # SD3
    ("sd35", re.compile(r"sd[._\-\s]*3[._\-\s]*5", re.I)),
    ("sd3", re.compile(r"sd[._\-\s]*3(?![\s._\-]*5)", re.I)),  # SD3 but not SD3.5
    # SDXL derivatives
    ("pony", re.compile(r"\bpony\b", re.I)),
    ("illustrious", re.compile(r"\billustrious\b", re.I)),
    ("noobai", re.compile(r"\bnoobai\b", re.I)),
    ("animagine", re.compile(r"\banimagine\b", re.I)),
    ("sdxl", re.compile(r"\b(sdxl|sd_xl|stable[._\-\s]*diffusion[._\-\s]*xl)\b", re.I)),
    # SD Legacy
    ("sd15", re.compile(r"\b(sd[._\-\s]*1[._\-\s]*5|sd15|sd1[._\-\s]5)\b", re.I)),
    ("sd2", re.compile(r"\b(sd[._\-\s]*2[._\-\s]*(1|0|base|768)|sd2[._\-\s]1)\b", re.I)),
    ("stable_cascade", re.compile(r"\b(stable[._\-\s]*cascade|s[._\-\s]*cascade)\b", re.I)),
    # Other models
    ("anima", re.compile(r"\banima\b", re.I)),
    ("qwen_image", re.compile(r"\bqwen[._\-\s]*(image|img)\b", re.I)),
    ("hidream", re.compile(r"\bhidream\b", re.I)),
    ("hunyuan_image", re.compile(r"\bhunyuan[._\-\s]*(image|img|dit)\b", re.I)),
    ("kolors", re.compile(r"\bkolors?\b", re.I)),
    ("pixart", re.compile(r"\bpixart\b", re.I)),
    ("playground", re.compile(r"\bplayground\b", re.I)),
]

# ── 语义角色关键词 ──
_ROLE_PATTERNS: list[tuple[str, re.Pattern]] = [
    ("character", re.compile(r"\b(characters?|oc|original[._\-\s]*character)\b", re.I)),
    ("style", re.compile(r"\b(styles?|aesthetic|artstyle)\b", re.I)),
    ("detail", re.compile(r"\b(details?|detailer|add[._\-\s]*detail|enhance)\b", re.I)),
    ("concept", re.compile(r"\b(concepts?|design)\b", re.I)),
    ("pose", re.compile(r"\b(poses?|action|dynamic)\b", re.I)),
    ("clothing", re.compile(r"\b(cloth|outfit|costume|uniform|dress)\b", re.I)),
    ("effect", re.compile(r"\b(effects?|vfx|lighting|glow|sparkle)\b", re.I)),
    ("fix", re.compile(r"\b(fix|repair|hand[._\-\s]*fix|face[._\-\s]*fix)\b", re.I)),
]

# ── checkpoint 检测 ──
_CHECKPOINT_KEYWORDS = re.compile(
    r"\b(checkpoint|base[._\-\s]*model|ckpt|full)\b", re.I
)

# ── NSFW 检测 ──
_NSFW_KEYWORDS = re.compile(
    r"\b(nsfw|explicit|r18|adult|hentai|lewd|ecchi)\b", re.I
)

# ── 清理: 去除版本号和常见后缀 ──
_CLEAN_PATTERNS = [
    re.compile(r"v\d+([._\-\s]*\d+)*"),  # v1, v2.0, v3-1
    re.compile(r"\.safetensors$|\.ckpt$|\.pt$|\.bin$|\.pth$", re.I),
    re.compile(r"[._\-]+"),  # 分隔符转空格
]


def _clean_name(filename: str) -> str:
    """移除扩展名、版本号、分隔符, 返回可搜索的纯文本。"""
    s = filename
    for pat in _CLEAN_PATTERNS:
        s = pat.sub(" ", s)
    return " ".join(s.lower().split())


def infer_architecture_family(filename: str) -> Optional[str]:
    """从文件名推断 architecture_family, 返回标准化枚举值或 None。

    优先级: 更具体的模式优先 (如 flux2_dev 优先于 flux1_dev)。
    """
    for family, pattern in _ARCH_PATTERNS:
        if pattern.search(filename):
            return family
    return None


def infer_semantic_role(filename: str) -> Optional[str]:
    """从文件名推断 semantic_role。"""
    for role, pattern in _ROLE_PATTERNS:
        if pattern.search(filename):
            return role
    return None


def infer_asset_type(filename: str, file_size_bytes: Optional[int] = None) -> Optional[str]:
    """推断资产类型: checkpoint / lora / vae / controlnet / embedding。

    - 仅凭文件名含 checkpoint 关键词或文件大小 > 2GB → checkpoint
    - 文件大小 < 500MB → lora (最常见)
    - 否则 None (让用户自行判断)
    """
    lower = filename.lower()
    if "vae" in lower and not "lora" in lower:
        return "vae"
    if "controlnet" in lower or "control_net" in lower or "cn" in lower.split("_"):
        return "controlnet"
    if "embedding" in lower or "textual_inversion" in lower:
        return "embedding"
    if "upscale" in lower or "upscaler" in lower:
        return "upscaler"

    if _CHECKPOINT_KEYWORDS.search(filename):
        return "checkpoint"

    if file_size_bytes is not None:
        if file_size_bytes > 2_000_000_000:  # >2GB
            return "checkpoint"
        if file_size_bytes < 500_000_000:  # <500MB
            return "lora"

    # heuristic: most safetensors files < 500MB are LoRAs
    if file_size_bytes is not None and file_size_bytes < 500_000_000:
        return "lora"

    return None


def infer_display_name(filename: str) -> str:
    """从文件名生成可读的 display_name。"""
    cleaned = _clean_name(filename)
    # 首字母大写
    return " ".join(w[0].upper() + w[1:] if len(w) > 1 else w.upper() for w in cleaned.split())


def infer_nsfw_flag(filename: str) -> bool:
    """检测文件名中的 NSFW 标记。"""
    return bool(_NSFW_KEYWORDS.search(filename))


def infer_all(filename: str, file_size_bytes: Optional[int] = None) -> dict:
    """从文件名一次性推断所有可推断的元数据字段。

    Returns:
        {
            "architecture_family": str | None,
            "semantic_role": str | None,
            "asset_type": str | None,
            "display_name": str,
            "is_nsfw": bool,
            "source": "filename_inference",  # 标记来源以便前端区分置信度
        }
    """
    return {
        "architecture_family": infer_architecture_family(filename),
        "semantic_role": infer_semantic_role(filename),
        "asset_type": infer_asset_type(filename, file_size_bytes),
        "display_name": infer_display_name(filename),
        "is_nsfw": infer_nsfw_flag(filename),
        "source": "filename_inference",
    }
