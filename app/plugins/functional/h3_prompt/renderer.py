"""H3 T2VA 确定性渲染器 — 套皮输入 → Minimax H3 三字段提示词（无 LLM）。

 canonical 依据：内部 h3-prompt-writing 规范
 references/base-en.txt（T2VA：无对齐行，直出三字段）。
 8s 双镜：[Shot 1] 0-4s 钩子 + [Shot 2] At 00:04.000 证明+CTA。
 右下角预留第二截红包 overlay 安全区。
"""
from __future__ import annotations
from typing import Dict, Any, List


def _cut_at(duration_s: int) -> str:
    half = duration_s // 2
    return f"00:{half:02d}.000"


def render_h3_t2va(title: str, look_en: str, hook_cn: str, cta_cn: str,
                   aspect: str = "3:4", duration_s: int = 8) -> str:
    """纯函数：渲染单条 H3 T2VA 提示词。"""
    look = (look_en or "").strip()
    # 输入 look_en 自带旧比例/质量前缀时剥掉，避免和竖屏3:4打架
    import re as _re
    look = _re.sub(r"^\s*9:16\s*vertical\s*,\s*", "", look, flags=_re.I)
    look = _re.sub(r"^\s*(master quality\s*,\s*best quality\s*,\s*)", "", look, flags=_re.I)
    # 去掉 look 里自带的比例词，避免和竖屏3:4打架，锚点保留人物+服装+场景
    cut = _cut_at(duration_s)
    imm = (
        f"[Shot 1] 2D-animated anime style, vertical {aspect} portrait composition, "
        f"master quality, best quality, total duration {duration_s} seconds. "
        f"Centered medium shot of {look}. "
        f"The character holds a blank white paper sheet toward the viewer, presenting it with a lively gesture. "
        f"The camera pushes in with small amplitude at slow speed toward her face and the blank paper. "
        f"She lifts the paper playfully, eyes bright, keeping the same hair, outfit and colors as the anchor throughout. "
        f"The young woman (S1) says: <d>[Chinese] {hook_cn}</d> "
        f"lower-right corner left empty for second red packet overlay, kept clear and unobstructed. "
        f"[Shot 2] At {cut}, the camera cuts to a close-up transformation result revealing the same character, "
        f"{look}, now as vivid full-color illustration leaping from the paper becoming alive, "
        f"winking and doing phone-chain swinging gesture with right hand, left hand pointing to the empty lower-right corner. "
        f"The camera pulls out with small amplitude at slow speed, revealing her upper body and gesturing hand. "
        f"The young woman (S1) says: <d>[Chinese] {cta_cn}</d> "
        f"Motion limited to three events only, smooth anime timing, consistent anchor."
    )
    snd = ("overall_soundscape: soft indoor room tone, light paper rustle, "
           "subtle whoosh on transformation, sparkling chime for chain gesture, "
           "clear centered female voice dialogue.")
    mus = ("non_diegetic_music: cheerful pop electronic loop, light synth bells and bouncy bass, "
           "upbeat playful mood, low volume under dialogue, continuous for "
           f"{duration_s} seconds.")
    return (f"integrated_multimodal_description: {imm}\n\n{snd}\n\n{mus}")


def lint_h3(h3_prompt: str, duration_s: int = 8) -> List[str]:
    """纯函数门禁：H3 三字段 + 双镜 + 对白 + 红包安全区。"""
    w: List[str] = []
    if not h3_prompt:
        return ["h3_prompt 为空"]
    for f in ("integrated_multimodal_description", "overall_soundscape", "non_diegetic_music"):
        if f not in h3_prompt:
            w.append(f"缺字段 {f}")
    if "[Shot 1]" not in h3_prompt:
        w.append("缺 [Shot 1]")
    if f"[Shot 2] At {_cut_at(duration_s)}" not in h3_prompt:
        w.append(f"缺 [Shot 2] At {_cut_at(duration_s)}")
    if "<d>[Chinese]" not in h3_prompt:
        w.append("缺中文对白 <d>[Chinese]")
    if "lower-right corner left empty" not in h3_prompt:
        w.append("缺红包安全区声明")
    return w
