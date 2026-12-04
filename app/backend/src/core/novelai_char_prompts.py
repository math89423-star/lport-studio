# backend/app/core/novelai_char_prompts.py
# NovelAI V4+ 分角色提示词（Multi-Character Prompting）的归一与线格式组装。
#
# 官方语义：
#   https://docs.novelai.net/en/image/multiplecharacters/
#   - base prompt 决定画面（场景/风格/人数），character prompt 逐个描述角色，
#     官方原话是 "minimizes information leakage"（减少角色间信息串味）。
#   - 人数 tag（1girl / 2girls / 3others）**必须放 base prompt**；
#     每个角色块里只写 girl / boy / other，**不带数字**。
#   - 角色块顺序 = 画面顺序（上到下、左到右）；use_order 控制是否遵序。
#   - 交互动作用 source# / target# / mutual# 前缀写在角色块里。
#   - 角色位置：use_coords=true 时按 centers 摆放；**V4/V4.5 只认 5x5 网格**。
#   - 角色负向（Undesired Content）是官方推荐的"防串味"手段，写进
#     v4_negative_prompt.caption.char_captions。
#   - 角色上限：V4 六个，V5 二十二。
#
# 线格式（parameters 里的三处，缺一即 500 / 语义丢失）：
#   v4_prompt.caption.base_caption          = 场景/风格/质量栈/人数
#   v4_prompt.caption.char_captions[]       = [{char_caption, centers}]
#   v4_negative_prompt.caption.char_captions[] = 与正向 **1:1 对齐**（可为空串）
#   characterPrompts[]                      = 兼容字段 [{prompt, uc, center, enabled}]
#
# 本模块是纯函数，不发网络、不碰 DB —— provider 与 translator 共用同一套口径，
# 避免"翻译层切了、线格式层没切"这类半截实现。

import re
from typing import Any, Dict, List, Tuple

# ── 人数 tag ────────────────────────────────────────────────────────────────
# 官方口径：人数只在 base；角色块里只留不带数字的 girl/boy/other。
_COUNT_TAG_RE = re.compile(r"^(\d+)(girls?|boys?|others?)$")
# 角色块里要剥掉的数量修饰词（solo 是"单人"语义，多角色时必须去掉）
_CHAR_STRIP_TAGS = frozenset({"solo"})

# V4 / V4.5 位置网格（官方明说限制在 5x5）
_V4_GRID = (0.1, 0.3, 0.5, 0.7, 0.9)

MAX_CHARS_V4 = 6
MAX_CHARS_V5 = 22


def is_v5_family(model: str) -> bool:
    return "diffusion-5" in str(model or "").lower()


def max_characters(model: str) -> int:
    """该模型最多能带几个角色块（V4 六个 / V5 二十二）。"""
    return MAX_CHARS_V5 if is_v5_family(model) else MAX_CHARS_V4


def _split_tags(text: str) -> List[str]:
    return [t.strip() for t in str(text or "").split(",") if t.strip()]


def _join_tags(tags: List[str]) -> str:
    return ", ".join(t for t in tags if t)


def normalize_char_caption(text: str) -> str:
    """角色块归一：去掉人数 tag（转成不带数字的 girl/boy/other）、去掉 solo。"""
    out: List[str] = []
    for tag in _split_tags(text):
        low = tag.lower()
        m = _COUNT_TAG_RE.match(low)
        if m:
            kind = m.group(2).lower()
            singular = kind.rstrip("s")
            # 1girl/2girls/3others → girl / girl / other
            out.append(singular)
            continue
        if low in _CHAR_STRIP_TAGS:
            continue
        out.append(tag)
    return _join_tags(out)


def strip_solo(text: str) -> str:
    """base 里去掉 solo（多角色时 solo 与画面矛盾）。"""
    tags = [t for t in _split_tags(text) if t.lower() not in _CHAR_STRIP_TAGS]
    return _join_tags(tags)


def _snap_position(x: float, y: float, model: str) -> Dict[str, float]:
    """V4/V4.5 位置只认 5x5 网格；V5 允许连续坐标。"""
    if not is_v5_family(model):
        def snap(v: float) -> float:
            return min(_V4_GRID, key=lambda g: abs(g - v))
        x, y = snap(x), snap(y)
    return {"x": round(float(x), 4), "y": round(float(y), 4)}


def _iter_character_prompts(raw: Any) -> List[Dict[str, Any]]:
    """归一外部传入的 character_prompts 结构。

    接受三种写法：
      - [{"prompt": "...", "negative": "...", "position": {"x":..,"y":..}}]
      - [{"prompt": "...", "uc": "...", "center": {"x":..,"y":..}}]   # NAI 兼容字段同名
      - "第一行\\n第二行"（模板面板文本域：一行一个角色）或 ["a", "b"]
    """
    if isinstance(raw, str):
        raw = [ln for ln in raw.splitlines()]
    if not isinstance(raw, (list, tuple)):
        return []
    out: List[Dict[str, Any]] = []
    for item in raw:
        if isinstance(item, str):
            item = {"prompt": item}
        if not isinstance(item, dict):
            continue
        prompt = str(item.get("prompt") or item.get("char_caption") or "").strip()
        if not prompt:
            continue
        negative = str(item.get("negative") or item.get("uc") or "").strip()
        pos = item.get("position") or item.get("center")
        out.append({"prompt": prompt, "negative": negative, "position": pos})
    return out


def build_char_caption_blocks(
    character_prompts: Any,
    model: str = "",
) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]], bool, List[Dict[str, Any]]]:
    """组装分角色线格式。

    返回 (正向块, 负向块, use_coords, 归一后的角色列表)。
    - 正负两块**必须 1:1**（官方/实测客户端都要求），没有专属负向时给空串。
    - use_coords 只在调用方**显式给了位置**时才为 true（否则让模型自己选位置）。
    """
    limit = max_characters(model)
    chars = _iter_character_prompts(character_prompts)[:limit]

    pos_blocks: List[Dict[str, Any]] = []
    neg_blocks: List[Dict[str, Any]] = []
    use_coords = False

    for cp in chars:
        caption = normalize_char_caption(cp["prompt"])
        if not caption:
            continue
        centers = [{"x": 0.5, "y": 0.5}]
        raw_pos = cp.get("position")
        if isinstance(raw_pos, dict):
            try:
                cx = float(raw_pos.get("x", 0.5))
                cy = float(raw_pos.get("y", 0.5))
            except (TypeError, ValueError):
                cx, cy = 0.5, 0.5
            centers = [dict(_snap_position(cx, cy, model))]
            use_coords = True
        pos_blocks.append({"char_caption": caption, "centers": centers})
        neg_blocks.append({
            "char_caption": normalize_char_caption(cp["negative"]) if cp["negative"] else "",
            "centers": [dict(c) for c in centers],
        })

    return pos_blocks, neg_blocks, use_coords, chars


def build_character_prompts_field(character_prompts: Any, model: str = "") -> List[Dict[str, Any]]:
    """兼容字段 characterPrompts（官方前端同款形状）。"""
    _, _, _, chars = build_char_caption_blocks(character_prompts, model)
    out: List[Dict[str, Any]] = []
    for cp in chars:
        pos = cp.get("position")
        center = {"x": 0.5, "y": 0.5}
        if isinstance(pos, dict):
            try:
                center = _snap_position(float(pos.get("x", 0.5)), float(pos.get("y", 0.5)), model)
            except (TypeError, ValueError):
                pass
        out.append({
            "prompt": cp["prompt"],
            "uc": cp["negative"],
            "center": center,
            "enabled": True,
        })
    return out
