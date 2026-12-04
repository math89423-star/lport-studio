"""SoM（Set-of-Marks）分割定位：切一次块，全部件一次定完。

流程：原图 → MobileSAM 切块（用完即卸载，不占显存）
     → 编号拼图存 outputs → VLM 看拼图一次指认全部件 → {部件: mask框}。

框坐标系：拼图 px（model_w/model_h 随结果返回，前端按原图比例换算）。
"""

import hashlib
import json
import os
import re
import sys
from pathlib import Path
from typing import Any, Dict, List


class SomError(ValueError):
    pass


def _ensure_plugins_path() -> None:
    app_dir = Path(__file__).parents[3]
    plugins_path = app_dir / "plugins"
    if str(plugins_path) not in sys.path:
        sys.path.insert(0, str(plugins_path))


# ── 分割调用（二选一，后端进程不碰 torch） ──
# 1) docker 部署：SOM_URL 指向 som 服务（HTTP，共享 outputs 卷）
# 2) 本地直跑：LPORT_SAM_PYTHON 指向可用 python，用 worker.py 子进程
_SOM_URL = os.environ.get("SOM_URL", "").rstrip("/")
_SAM_PYTHON = os.environ.get("LPORT_SAM_PYTHON", "")
_WORKER = str(Path(__file__).parents[2] / "som_worker" / "worker.py")


def _run_http(image_ref: str) -> Dict[str, Any]:
    """经 som 服务切块。返回 {panel_url, model_w, model_h, masks}，失败抛 SomError。"""
    import httpx
    try:
        with httpx.Client(timeout=600.0) as c:
            r = c.post(f"{_SOM_URL}/segment", json={"image_ref": image_ref})
            r.raise_for_status()
            out = r.json()
    except Exception as e:
        raise SomError(f"分割服务不可用({ _SOM_URL }): {e}")
    if not isinstance(out, dict) or not isinstance(out.get("masks"), list):
        raise SomError(f"分割返回异常: {str(out)[:120]}")
    if out.get("error"):
        raise SomError(f"分割失败: {out['error']}")
    return out


def _run_subprocess(image_abs: str, panel_abs: str) -> Dict[str, Any]:
    """本地子进程切块（无 docker 时回退）。返回 {model_w, model_h, masks}。"""
    import subprocess
    if not _SAM_PYTHON or not os.path.isfile(_SAM_PYTHON):
        raise SomError("分割未配置（docker 起 som 服务，或设 LPORT_SAM_PYTHON）")
    if not os.path.isfile(_WORKER):
        raise SomError(f"分割 worker 缺失: {_WORKER}")
    req = json.dumps({"image": image_abs, "panel": panel_abs})
    try:
        p = subprocess.run(
            [_SAM_PYTHON, _WORKER], input=req, capture_output=True,
            text=True, timeout=600,
            env={**os.environ, "LPORT_MOBILE_SAM": os.environ.get("LPORT_MOBILE_SAM", "")},
        )
    except subprocess.TimeoutExpired:
        raise SomError("分割超时（600s）")
    if p.returncode != 0:
        tail = (p.stderr or "").strip().splitlines()[-3:]
        raise SomError("分割失败: " + " | ".join(tail))
    try:
        out = json.loads((p.stdout or "").strip().splitlines()[-1])
    except Exception:
        raise SomError("分割返回解析失败")
    if not isinstance(out, dict) or not isinstance(out.get("masks"), list):
        raise SomError("分割返回格式异常")
    return out


# ── 内存缓存（同图不重切，最多 8 张） ──

_SEG_CACHE: Dict[str, Dict[str, Any]] = {}


def _resolve_abs(image_ref: str) -> str:
    """image_ref（/api/…、http、dataURL、本地路径）解成原图绝对路径（只读，不转码）。"""
    if isinstance(image_ref, str) and image_ref.startswith("/api/generate/image/"):
        relative = image_ref[len("/api/generate/image/"):]
        p = Path.cwd() / "data" / "outputs" / relative
        if not p.is_file():
            raise SomError(f"原图不存在: {image_ref}")
        return str(p.resolve())
    if isinstance(image_ref, str) and image_ref.startswith(("http://", "https://")):
        import httpx
        import tempfile
        with httpx.Client(timeout=30.0, follow_redirects=True) as c:
            r = c.get(image_ref)
            r.raise_for_status()
            fd, tmp = tempfile.mkstemp(suffix=".img", prefix="som_")
            with os.fdopen(fd, "wb") as f:
                f.write(r.content)
            return tmp
    if isinstance(image_ref, str) and image_ref.startswith("data:"):
        import base64
        import tempfile
        comma = image_ref.find(",")
        fd, tmp = tempfile.mkstemp(suffix=".img", prefix="som_")
        with os.fdopen(fd, "wb") as f:
            f.write(base64.b64decode(image_ref[comma + 1:]))
        return tmp
    p = Path(image_ref)
    if not p.is_file():
        raise SomError(f"原图不存在: {image_ref}")
    return str(p.resolve())


def segment_image(image_ref: str) -> Dict[str, Any]:
    """切块 + 存编号拼图。返回 {panel_url, model_w, model_h, masks:[{id,x,y,w,h,area}]}。"""
    if image_ref in _SEG_CACHE:
        return _SEG_CACHE[image_ref]
    from src.core.config import Config

    if _SOM_URL:
        out = _run_http(image_ref)
        result = {
            "panel_url": out["panel_url"],
            "model_w": out["model_w"], "model_h": out["model_h"],
            "masks": out["masks"],
        }
        _SEG_CACHE[image_ref] = result
        while len(_SEG_CACHE) > 8:
            _SEG_CACHE.pop(next(iter(_SEG_CACHE)))
        return result

    image_abs = _resolve_abs(image_ref)
    digest = hashlib.md5(image_ref.encode()).hexdigest()[:10]
    fname = f"som_{digest}.png"
    fpath = os.path.join(Config.OUTPUT_DIR, "pipeline_uploads", fname)
    os.makedirs(os.path.dirname(fpath), exist_ok=True)

    out = _run_subprocess(image_abs, fpath)
    result = {
        "panel_url": f"/api/generate/image/pipeline_uploads/{fname}",
        "model_w": out["model_w"], "model_h": out["model_h"],
        "masks": out["masks"],
    }
    _SEG_CACHE[image_ref] = result
    while len(_SEG_CACHE) > 8:
        _SEG_CACHE.pop(next(iter(_SEG_CACHE)))
    return result


_SOM_SYS = (
    "你是视觉指认器。图上有白色数字标记的彩色半透明区域（0、1、2…），"
    "用户给你一个部件列表，你说出每个部件在哪个编号里。只输出一个 JSON 对象，"
    "不要解释，不要 markdown。\n"
    '格式：{"0": 编号, "1": 编号, …}，键是部件序号（字符串），值是区域编号；'
    "找不到写 -1，一个编号可被多个部件引用。"
)


def _parse_mapping(text: str, n: int) -> Dict[str, int]:
    mapping: Dict[str, int] = {}
    if text:
        try:
            cand = text.strip()
            m = re.search(r"```(?:json)?\s*([\s\S]*?)```", cand)
            if m:
                cand = m.group(1)
            mm = re.search(r"\{.*\}", cand, re.S)
            obj = json.loads(mm.group(0)) if mm else json.loads(cand)
            if isinstance(obj, dict):
                for k, v in obj.items():
                    mapping[str(k)] = int(v)
        except Exception:
            pass
    return {str(i): mapping.get(str(i), -1) for i in range(n)}


async def ground_all_parts(image_ref: str, parts: List[str],
                           vlm_config_id: str = "") -> Dict[str, Any]:
    """一次指认全部件。parts 最多 24 个。返回 {model_w, model_h, mapping:{序号:{mask_id,x,y,w,h}}}。"""
    parts = [str(p)[:120] for p in parts if str(p).strip()][:24]
    if not parts:
        raise SomError("部件列表为空")
    seg = segment_image(image_ref)
    masks = seg["masks"]
    if not masks:
        raise SomError("没有切出可用区域")

    _ensure_plugins_path()
    try:
        from functional.common.llm.llm_client import LLMClient
        from functional.visual_blueprint_system.vision_blueprint.core.image_processor import (
            ImageProcessor,
        )
    except ImportError as e:
        raise SomError(f"视觉组件不可用: {e}")
    client = LLMClient()
    try:
        cfg = client.get_llm_config_from_db(
            vlm_config_id or client.get_default_vlm_config_id() or client.get_default_llm_config_id()
        )
    except Exception as e:
        raise SomError(f"VLM 配置不可用: {e}")
    if not cfg:
        raise SomError("没有可用的 VLM 配置")

    b64, mime = ImageProcessor().encode_image
    listing = "\n".join(f"{i} {p}" for i, p in enumerate(parts))
    text, _t, _r = await client.call_api(
        llm_config=cfg,
        system_prompt=_SOM_SYS,
        user_prompt=f"部件列表（序号+名称）：\n{listing}",
        image_base64=b64,
        image_mime=mime,
        requested_max_tokens=1024,
        json_mode=True,
    )
    raw_map = _parse_mapping(text or "", len(parts))
    by_id = {m["id"]: m for m in masks}
    mapping: Dict[str, Any] = {}
    for k, mid in raw_map.items():
        m = by_id.get(mid)
        mapping[k] = {
            "mask_id": mid,
            "x": m["x"], "y": m["y"], "w": m["w"], "h": m["h"],
        } if m else {"mask_id": -1, "x": 0, "y": 0, "w": 0, "h": 0}
    return {"model_w": seg["model_w"], "model_h": seg["model_h"],
            "panel_url": seg["panel_url"], "mapping": mapping}
