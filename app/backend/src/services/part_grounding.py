"""VLM 视觉定位：原图 + 部件描述 → 0-1000 相对框（无落盘无入库）。

给视觉拆解技能"按节点切局部图"用：vision_blueprint IR 不带坐标，
定位单独走一次 VLM grounding 调用。
"""

import json
import re
import sys
from pathlib import Path
from typing import Any, Dict


class GroundError(ValueError):
    pass


def _ensure_plugins_path() -> None:
    app_dir = Path(__file__).parents[3]
    plugins_path = app_dir / "plugins"
    if str(plugins_path) not in sys.path:
        sys.path.insert(0, str(plugins_path))


_GROUND_SYS = (
    "你是视觉定位器。看图找用户描述的部件，只输出一个 JSON 对象，"
    "不要解释，不要 markdown。\n"
    '格式：{"x":左, "y":上, "w":宽, "h":高, "found": true/false}。\n'
    "坐标系：相对全图 0-1000（x 左→右，y 上→下），w/h 为宽高。\n"
    "框要贴合部件外轮廓，留约 5% 边距；图里没有该部件时 found 写 false，"
    "框给全图 {\"x\":0,\"y\":0,\"w\":1000,\"h\":1000}。"
)


def _parse_box(text: str) -> Dict[str, Any]:
    """从 VLM 输出里抠框，失败抛 GroundError。"""
    box: Dict[str, Any] = {}
    if text:
        try:
            cand = text.strip()
            m = re.search(r"```(?:json)?\s*([\s\S]*?)```", cand)
            if m:
                cand = m.group(1)
            mm = re.search(r"\{.*\}", cand, re.S)
            obj = json.loads(mm.group(0)) if mm else json.loads(cand)
            if isinstance(obj, dict):
                box = obj
        except Exception:
            box = {}
    if not box:
        raise GroundError("VLM 未返回可用坐标")
    try:
        x = max(0, min(1000, int(float(box.get("x", 0)))))
        y = max(0, min(1000, int(float(box.get("y", 0)))))
        w = max(0, min(1000 - x, int(float(box.get("w", 0)))))
        h = max(0, min(1000 - y, int(float(box.get("h", 0)))))
    except Exception:
        raise GroundError("VLM 坐标非法")
    found = bool(box.get("found", True)) and w >= 20 and h >= 20
    if not found:
        return {"x": 0, "y": 0, "w": 1000, "h": 1000, "found": False}
    return {"x": x, "y": y, "w": w, "h": h, "found": True}


async def ground_part(image_ref: str, part_text: str, vlm_config_id: str = "") -> Dict[str, Any]:
    """定位部件 → {x, y, w, h, found}。拿不到配置/图片/坐标抛 GroundError。"""
    _ensure_plugins_path()
    try:
        from functional.common.llm.llm_client import LLMClient
        from functional.visual_blueprint_system.vision_blueprint.core.image_processor import (
            ImageProcessor,
        )
    except ImportError as e:
        raise GroundError(f"视觉组件不可用: {e}")

    client = LLMClient()
    try:
        cfg = client.get_llm_config_from_db(
            vlm_config_id or client.get_default_vlm_config_id() or client.get_default_llm_config_id()
        )
    except Exception as e:
        raise GroundError(f"VLM 配置不可用: {e}")
    if not cfg:
        raise GroundError("没有可用的 VLM 配置（去系统设置里激活一个）")

    try:
        # 定位用 2048 长边足够（坐标是相对值，回原图映射无损）
        b64, mime = ImageProcessor().encode_image
    except Exception as e:
        raise GroundError(f"原图读取失败: {e}")

    text, _trunc, _raw = await client.call_api(
        llm_config=cfg,
        system_prompt=_GROUND_SYS,
        user_prompt=f"定位目标：{part_text[:300]}",
        image_base64=b64,
        image_mime=mime,
        requested_max_tokens=512,
        json_mode=True,
    )
    return _parse_box(text or "")
