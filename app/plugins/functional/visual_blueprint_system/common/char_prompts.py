"""分角色提示词（NovelAI V4+ Multi-Character Prompting）解析与拼接 — 翻译层共享模块

纯函数模块（不依赖插件运行时，也不依赖后端镜像内的模块）：
- extract_character_prompts: 从 LLM 原文里摘 `<<<CHAR>>>…<<<ENDCHAR>>>` 块（正文串列表，老接口，行为不变）
- extract_character_blocks: 同上，但逐块拆出 `prompt / negative / position` 结构化形态
- compose_flat_prompt:     把「画面层 + 角色层」拼回一条扁平提示词（旧链路兜底）

块内可选子标记（都没有 = 老格式纯正文块，行为与旧版完全一致）：
- `<<<NEG>>>…<<<ENDNEG>>>`：该角色专属负向（防肢体崩坏 + 防串味点名），可没有
- `<<<POS x=0.35 y=0.55>>>`：该角色站位（V4 只认 5x5 网格，V5 连续坐标）；
  分镜没给站位就别写，不写 = 让模型按块顺序自己排

★ 为什么这份口径在插件侧自包含、而不是 import 后端 core：
  插件目录（app/plugins）在容器里是**挂载**的，后端代码（app/backend/src）是**打进镜像**的。
  插件一旦 import 一个镜像里没有的新模块，整个插件加载器就会挂 → 整条链断。
  所以插件侧必须能独立存活；后端 provider 侧另有一份线格式实现（src/core/novelai_char_prompts.py），
  两边的「人数 tag → 类型词」规则由 tests/test_novelai_char_prompts.py 的对拍用例锁住。
  结构化块形状（prompt/negative/position）与后端的 _iter_character_prompts 输入口径对齐。
"""

from __future__ import annotations

import re
from typing import Any, Dict, List, Sequence, Union

# 人数 tag：1girl / 2girls / 3others …
_COUNT_TAG_RE = re.compile(r"^(\d+)(girls?|boys?|others?)$")
# 角色块里要剥掉的数量修饰词（solo 是「单人」语义，多角色时必须去掉）
_CHAR_STRIP_TAGS = frozenset({"solo"})

# LLM 用 <<<CHAR>>>…<<<ENDCHAR>>> 逐个交付角色层提示词（可重复多次）。
# 没有这个块的输出 = 老格式（扁平单条），行为与旧版完全一致。
_CHAR_BLOCK_RE = re.compile(r"<<<\s*CHAR\s*>>>\s*(.*?)\s*<<<\s*ENDCHAR\s*>>>", re.S | re.I)
# 块内可选子标记：专属负向 / 站位（都没有 = 老格式纯正文块）。
_NEG_BLOCK_RE = re.compile(r"<<<\s*NEG\s*>>>\s*(.*?)\s*<<<\s*ENDNEG\s*>>>", re.S | re.I)
_POS_MARK_RE = re.compile(r"<<<\s*POS\b([^>]*)>>>", re.S | re.I)
_POS_KV_RE = re.compile(r"(?i)\b([xy])\s*[:=]\s*(-?\d+(?:\.\d+)?)")
_POS_BARE_RE = re.compile(r"(-?\d+(?:\.\d+)?)\s*[,;\s]\s*(-?\d+(?:\.\d+)?)")


def extract_character_prompts(raw: str) -> List[str]:
    """从 LLM 原文里摘出分角色块（保持出现顺序 = 画面顺序）。

    只返回正文串（子标记会被剥掉）。要拿 negative/position 用
    extract_character_blocks。

    >>> extract_character_prompts(
    ...     "<<<PROMPT>>>a<<<END>>><<<CHAR>>>b<<<ENDCHAR>>>")
    ['b']
    """
    return [b["prompt"] for b in extract_character_blocks(raw)]


def _parse_position(attr: str) -> Dict[str, float] | None:
    """解析 POS 标记属性（`x=0.35 y=0.55` / `x:0.35,y:0.55` / `0.35, 0.55`）。

    两个值都必须在 [0, 1] 内，否则返回 None（调用方当没给位置处理）。
    """
    text = str(attr or "").strip()
    if not text:
        return None
    kv = dict(_POS_KV_RE.findall(text))
    if "x" in kv and "y" in kv:
        try:
            x, y = float(kv["x"]), float(kv["y"])
        except (TypeError, ValueError):
            return None
    else:
        m = _POS_BARE_RE.search(text)
        if not m:
            return None
        try:
            x, y = float(m.group(1)), float(m.group(2))
        except (TypeError, ValueError):
            return None
    if not (0.0 <= x <= 1.0 and 0.0 <= y <= 1.0):
        return None
    return {"x": round(x, 4), "y": round(y, 4)}


def extract_character_blocks(raw: str) -> List[Dict[str, Any]]:
    """从 LLM 原文里摘出分角色块的结构化形态（顺序 = 画面顺序）。

    每块返回 `{"prompt": …, "negative": …, "position": …}`：
    - prompt：剥掉子标记后的正文 tag 串（空块会被丢弃）；
    - negative：块内 `<<<NEG>>>` 的内容，没有就是 `""`；
    - position：块内 `<<<POS>>>` 解析出的 `{"x","y"}`，没给/非法就是 None。

    老格式纯正文块 → `{"prompt": 原文, "negative": "", "position": None}`，
    所以老调用方行为不变。
    """
    out: List[Dict[str, Any]] = []
    for m in _CHAR_BLOCK_RE.finditer(raw or ""):
        body = m.group(1) or ""
        negs = [n.group(1).strip() for n in _NEG_BLOCK_RE.finditer(body)]
        negative = ", ".join(n for n in negs if n)
        pos = None
        pm = _POS_MARK_RE.search(body)
        if pm:
            pos = _parse_position(pm.group(1))
        body = _NEG_BLOCK_RE.sub(" ", body)
        body = _POS_MARK_RE.sub(" ", body)
        prompt = " ".join(body.split())
        if prompt:
            out.append({"prompt": prompt, "negative": negative, "position": pos})
    return out


def _block_prompt(item: Union[str, Dict[str, Any]]) -> str:
    """角色块取值：str 原样，dict 取 prompt 字段（兼容新老两种上游）。"""
    if isinstance(item, dict):
        return str(item.get("prompt") or "")
    return str(item or "")


def _split_tags(text: str) -> List[str]:
    return [t.strip() for t in str(text or "").split(",") if t.strip()]


def normalize_char_caption(text: str) -> str:
    """角色块归一：人数 tag 转成**不带数字**的类型词，去掉 solo。

    官方口径：人数 tag（1girl/2girls）只放 base；角色块里只写 girl/boy/other。
    """
    out: List[str] = []
    for tag in _split_tags(text):
        low = tag.lower()
        m = _COUNT_TAG_RE.match(low)
        if m:
            out.append(m.group(2).lower().rstrip("s"))
            continue
        if low in _CHAR_STRIP_TAGS:
            continue
        out.append(tag)
    return ", ".join(out)


def _count_tag_type(count_tag: str) -> str:
    """人数 tag → 类型词（1girl→girl / 2boys→boy / 3others→other）。"""
    m = _COUNT_TAG_RE.match(str(count_tag or "").lower())
    return m.group(2).lower().rstrip("s") if m else ""


def count_tag_characters(prompt: str) -> int:
    """从 base 的**人数 tag** 推出画面里的角色数（0 = 推不出，别瞎猜）。

    识别的写法：2girls / 1boy / 3others / 2 girls / solo（=1）。
    多个数字 tag 按**加总**算（`1girl, 1boy` = 2 人，男女双人全靠它）；
    `solo` 只在没有数字 tag 时才按 1 算（`2girls, solo` = 2）。
    认不出的（multiple girls / girls / 没写人数）→ 返回 0（表示"未知"，
    调用方据此不做一致性校验，而不是当成 0 人）。
    """
    import re as _re
    s = str(prompt or "")
    total = 0
    for m in _re.finditer(r"\b(\d+)\s*(girls?|boys?|others?)\b", s, _re.IGNORECASE):
        try:
            total += int(m.group(1))
        except ValueError:
            continue
    if total > 0:
        return total
    if _re.search(r"\bsolo\b", s, _re.IGNORECASE):
        return 1
    return 0


def char_blocks_match_count(base_prompt: str, character_prompts: Sequence[Union[str, Dict[str, Any]]]) -> bool:
    """角色块数与 base 的人数 tag 是否一致。

    不一致 = 画面里会**少人或多人**（漏一个角色 = 画面里直接少一个人），
    属于交付缺陷，不能当合格。人数 tag 认不出时一律放行。
    """
    expected = count_tag_characters(base_prompt)
    if expected <= 0:
        return True
    return len([c for c in (character_prompts or []) if _block_prompt(c).strip()]) == expected


def compose_flat_prompt(base_prompt: str, character_prompts: Sequence[Union[str, Dict[str, Any]]]) -> str:
    """把「画面层 + 角色层」拼回**单条扁平提示词**（给只吃单条的旧链路兜底）。

    规则：
    - **人数 tag 留在 base 原位**（官方明写人数只在 base）；
    - 角色块插在人数 tag 之后（人数与角色都要在前段）；
    - 角色块里的类型词不带数字（与 base 的人数 tag 呼应）；
    - 单角色时去掉角色块开头的类型词（base 的 1girl 已经带了，重复会被读成多一个人）；
    - 找不到人数 tag 时，角色块追加到末尾。
    """
    caps = [normalize_char_caption(_block_prompt(c)) for c in (character_prompts or [])]
    caps = [c for c in caps if c]
    if not caps:
        return str(base_prompt or "").strip()

    tags = _split_tags(base_prompt)
    idx = next((i for i, t in enumerate(tags) if _COUNT_TAG_RE.match(t.lower())), None)
    if idx is None:
        return ", ".join(tags + caps)

    count = tags[idx]
    if len(caps) == 1:
        type_word = _count_tag_type(count)
        if type_word:
            ct = _split_tags(caps[0])
            if ct and ct[0].lower() == type_word:
                caps = [", ".join(ct[1:])]
    return ", ".join(tags[:idx + 1] + caps + tags[idx + 1:])
