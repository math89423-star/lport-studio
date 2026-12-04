# backend/app/services/ai/copilot/image_task.py
"""
ImageTask - 图像任务分类器（前置翻译链路的输入形态判定）

职责（0-LLM，纯正则 + 规则，确定性）：
- 判定本轮输入形态：纯文本 vs 文本+图像
- 文本+图像时再判定图片角色：reference（风格/角色/构图参考）
  vs edit_base（img2img 垫图重绘，图本身进生成管线）
- 产出 intent 可直接消费的 task_type + input_images，供各族 Translator
  选择生成/编辑 prompt 形态，供模板选择 img2img/requires_image

输入形态总览：
  (1) 纯文本描述 → 发散精修（expand_intent → IR → 各族翻译）
  (2) 文本 + 参考图 → analyze_image 理解参考 → IR（reference 不进生成管线）
  (3) 文本 + 垫图 → analyze_image 理解垫图 → IR + task_type=img2img（图进生成管线）

调用方：
- chat_service._assemble_context：分类 + 注入 [图像任务] 块（agent 理解任务需求）
- chat_service._execute_draw_hard_trigger：/draw 带图时分流 expand/analyze
- translator（经 BaseTranslator helper）：读 task_type/input_images 选 prompt 形态
"""

from __future__ import annotations

import re
from typing import Dict, Any, List, Optional

# ── 动词词库（edit 优先于 reference 判定） ──

_EDIT_PATTERNS = [
    r'重绘|改图|改一下|重画|以图生图|图生图',
    r'垫图|底图|在这张图.*基础|在原图.*基础|保持.*改|只改|局部重绘',
    r'把.*(?:这张|这幅|原|此)?.*图.*改|将.*图.*改',
    r'换.*(?:背景|衣服|服装|表情|姿态).*(?:这张|此|原图)',
    r'(?:背景|衣服|服装|表情|姿态|构图).*(?:换成|改成|换为|改为)',
    r'\bedit\b.*\bimage\b|\bredraw\b|\brepaint\b|\binpaint\b|\bimg2img\b',
    r'\bmodify\b.*\bimage\b|\bchange\b.*\bimage\b|\bbased on this image\b',
    r'\bkeep\b.*\bchange\b',
]

_REFERENCE_PATTERNS = [
    r'参考|参照|照着|按这个|借鉴|模仿|临摹',
    r'风格.*(?:参考|像|一样|类似)|按.*风格|画风.*参考',
    r'角色.*参考|构图.*参考|姿态.*参考',
    r'\breference\b|\brefer to\b|\bbased on\b.*\bstyle\b',
    r'\bin the style of\b|\buse\b.*\bas reference\b|\bstyle reference\b',
]

_EDIT_RE = re.compile("|".join(f"(?:{p})" for p in _EDIT_PATTERNS), re.IGNORECASE)
_REFERENCE_RE = re.compile("|".join(f"(?:{p})" for p in _REFERENCE_PATTERNS), re.IGNORECASE)


def classify_image_task(
    user_message: str,
    image_files: Optional[List[Dict[str, Any]]] = None,
) -> Dict[str, Any]:
    """分类本轮图像任务（确定性，无 LLM）。

    Args:
        user_message: 用户原始消息文本
        image_files: 本轮在场的图片 [{attachment_id, filename}]，顺序=上传顺序

    Returns:
        {
          "task_type": "txt2img" | "img2img",
          "input_images": [{"attachment_id", "filename", "role": "reference"|"edit_base"}],
          "reasoning": str（判定依据，供日志与排障）,
        }
    """
    images = [f for f in (image_files or []) if f.get("filename")]
    message = user_message or ""

    if not images:
        return {
            "task_type": "txt2img",
            "input_images": [],
            "reasoning": "无图片输入，走纯文本链路（发散精修）。",
        }

    has_edit = bool(_EDIT_RE.search(message))
    has_ref = bool(_REFERENCE_RE.search(message))

    if has_edit:
        # 最新一张为垫图，其余为参考（多图：垫图只取最新，避免多垫图歧义）
        stamped = []
        for i, f in enumerate(images):
            role = "edit_base" if i == len(images) - 1 else "reference"
            stamped.append({
                "attachment_id": f.get("attachment_id"),
                "filename": f.get("filename"),
                "role": role,
            })
        note = "同时命中参考词" if has_ref else "命中编辑词"
        return {
            "task_type": "img2img",
            "input_images": stamped,
            "reasoning": f"{note}，走 edit 垫图链路（最新图为垫图）。",
        }

    # 参考图（显式参考词，或无动词默认）：不进生成管线，只做理解
    stamped = [
        {"attachment_id": f.get("attachment_id"), "filename": f.get("filename"), "role": "reference"}
        for f in images
    ]
    note = "命中参考词" if has_ref else "有图但无编辑词，默认参考图"
    return {
        "task_type": "txt2img",
        "input_images": stamped,
        "reasoning": f"{note}，走文本+参考图链路（图只做理解，不进生成管线）。",
    }


def render_image_task_block(result: Dict[str, Any]) -> str:
    """渲染注入 LLM 上下文的 [图像任务] 块（agent 理解任务需求用）。"""
    task_type = result.get("task_type", "txt2img")
    images = result.get("input_images", [])
    if not images:
        return ""

    lines = [
        "[图像任务]（系统按“消息+图片”确定性判定，非 LLM 猜测）",
        f"- 输入形式：文本+图像（{len(images)} 张）",
        f"- task_type：{task_type}",
    ]
    role_labels = {"reference": "reference（参考：只做理解，不进生成管线）",
                   "edit_base": "edit_base（垫图：进 img2img 生成管线）"}
    for img in images:
        lines.append(f"- 图片：{img.get('filename')} = {role_labels.get(img.get('role'), img.get('role'))}")
    if task_type == "img2img":
        lines.append("- Agent 动作：先调 analyze_image 理解垫图（已有 IR 则复用）；"
                     "翻译用 Edit 指令形态；模板选 img2img/requires_image。")
    else:
        lines.append("- Agent 动作：按需调 analyze_image 理解参考图（风格/角色/构图）；"
                     "翻译用生成形态；模板选 txt2img。")
    lines.append(f"- 判定依据：{result.get('reasoning', '')}")
    return "\n".join(lines)


def stamp_intent(
    intent: Dict[str, Any],
    result: Dict[str, Any],
    descriptions: Optional[Dict[Any, str]] = None,
) -> Dict[str, Any]:
    """把图像任务分类结果盖印到 intent（加法，不覆盖已有 task_type）。

    单垫图约束：edit_base 有且仅有一张（最新图）。若输入含多个 edit_base
    （如历史脏数据），仅保留最后一张，其余降级为 reference。
    """
    import copy
    intent = copy.deepcopy(intent)
    if not intent.get("task_type"):
        intent["task_type"] = result.get("task_type", "txt2img")
    if "input_images" not in intent:
        raw = list(result.get("input_images", []))
        # 单垫图归一化：多个 edit_base → 仅保留最后一个
        edit_indices = [i for i, img in enumerate(raw)
                        if isinstance(img, dict) and img.get("role") == "edit_base"]
        if len(edit_indices) > 1:
            for i in edit_indices[:-1]:
                if isinstance(raw[i], dict):
                    raw[i] = dict(raw[i], role="reference")
        stamped = []
        for img in raw:
            if not isinstance(img, dict):
                continue
            entry = {
                "attachment_id": img.get("attachment_id"),
                "filename": img.get("filename"),
                "role": img.get("role", "reference"),
            }
            if descriptions:
                desc = descriptions.get(img.get("attachment_id"), "")
                if desc:
                    entry["description"] = desc
            stamped.append(entry)
        intent["input_images"] = stamped
    return intent


def is_edit_task(intent: Dict[str, Any]) -> bool:
    """intent 是否为 edit 任务（垫图进管线）。Translator 统一经此判定。"""
    task_type = str(intent.get("task_type", "txt2img") or "txt2img").lower().strip()
    if task_type == "img2img":
        return True
    for img in intent.get("input_images", []) or []:
        if isinstance(img, dict) and img.get("role") == "edit_base":
            return True
    return False


def reference_descriptions(intent: Dict[str, Any]) -> List[str]:
    """提取 intent 中参考图/垫图的文字描述（VLM 描述盖印时带入）。"""
    descs = []
    for img in intent.get("input_images", []) or []:
        if isinstance(img, dict):
            desc = img.get("description", "")
            if desc:
                descs.append(f"[{img.get('filename', 'image')}] {desc}")
    # 兼容旧 intent_expander_skill 提到的形态
    for img in intent.get("reference_images", []) or []:
        if isinstance(img, dict):
            desc = img.get("vlm_description") or img.get("description", "")
            if desc:
                descs.append(str(desc))
        elif isinstance(img, str) and img:
            descs.append(img)
    return [d for d in descs if d]


def record_image_task(session_id: str, result: Dict[str, Any]) -> bool:
    """把图像任务分类结果写入会话 source_meta.image_task（供模板选择等下游消费）。

    失败不抛异常（调用方已包 try/except，这里再兜一层）。
    """
    try:
        from src.models.chat_model import CopilotSession
        from src.core.extensions import db
        session = db.session.get(CopilotSession, session_id)
        if not session:
            return False
        meta: dict = dict(session.source_meta or {})
        meta["image_task"] = {
            "task_type": result.get("task_type", "txt2img"),
            "input_images": result.get("input_images", []),
            "reasoning": result.get("reasoning", ""),
        }
        session.source_meta = meta
        db.session.commit()
        return True
    except Exception:
        return False
