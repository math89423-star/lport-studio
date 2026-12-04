"""Suli export-bundle 草案包解析（纯函数，无落盘、无入库）。

包形态（Suli `GET /v1/director/export-bundle`）：
  manifest.json / screenplay_draft.md / outline.md / beats.json /
  shots.json / prompts.json / character.md / character.json / images/ …

产出对齐 `story_text` 输入：premise_text + package_json
（package_id / episode_id / shots / locks）。
"""

import io
import json
import zipfile
from typing import Any, Dict, List


class BundleError(ValueError):
    pass


def _read_text(zf: zipfile.ZipFile, path: str) -> str:
    try:
        return zf.read(path).decode("utf-8", "ignore")
    except KeyError:
        return ""


def _read_json(zf: zipfile.ZipFile, path: str) -> Any:
    raw = _read_text(zf, path).strip()
    if not raw:
        return None
    try:
        return json.loads(raw)
    except Exception:
        return None


def parse_draft_bundle(zip_bytes: bytes) -> Dict[str, Any]:
    """解析草案包 zip → {premise_text, package_json, summary}，非法包抛 BundleError。"""
    try:
        zf = zipfile.ZipFile(io.BytesIO(zip_bytes))
    except Exception:
        raise BundleError("不是合法的 zip 草案包")
    names = set(zf.namelist())
    if not names:
        raise BundleError("zip 为空")
    if "manifest.json" not in names and "shots.json" not in names \
            and "screenplay_draft.md" not in names and "outline.md" not in names:
        raise BundleError("不是草案包（缺 manifest.json/shots.json/screenplay_draft.md/outline.md）")

    manifest = _read_json(zf, "manifest.json") or {}
    screenplay = _read_text(zf, "screenplay_draft.md").strip()
    outline = _read_text(zf, "outline.md").strip()
    premise_text = screenplay or outline

    beats_raw = _read_json(zf, "beats.json") or []
    beats = [b for b in beats_raw if isinstance(b, dict)][:24] if isinstance(beats_raw, list) else []

    shots_raw = _read_json(zf, "shots.json") or []
    prompts_doc = _read_json(zf, "prompts.json") or {}
    prompts = prompts_doc.get("prompts") if isinstance(prompts_doc, dict) else {}
    if not isinstance(prompts, dict):
        prompts = {}
    shots: List[Dict[str, Any]] = []
    if isinstance(shots_raw, list):
        for s in shots_raw:
            if not isinstance(s, dict):
                continue
            sid = str(s.get("id") or s.get("shot_id") or "")
            try:
                dur = float(s.get("duration_s", s.get("duration_seconds", 0)) or 0)
            except Exception:
                dur = 0
            row = {
                "shot_id": sid,
                "duty_cn": s.get("duty") or s.get("duty_cn") or s.get("purpose") or "",
                "duty_en": s.get("duty_en") or "",
                "duration_s": dur,
                "sound_cn": s.get("sound") or s.get("sound_cn") or "",
                "key_text_en": s.get("key_text_en") or "",
                "tier": s.get("tier") or "",
                "ref_mode": s.get("ref_mode") or "",
                "assembled_en": str(prompts.get(sid) or ""),
            }
            # 透传 Suli 侧已有英文/参考口径（有就带，无不编造）：video_prompt 按此结算，
            # 缺英文时 video_prompt 用占位 + ref_note 明示，不拿中文硬拼。
            for k in ("gen_mode", "camera", "images", "first_image", "water_level"):
                v = s.get(k)
                if v not in (None, "", []):
                    row[k] = v
            shots.append(row)

    if not premise_text and not shots:
        raise BundleError("包里没有可用内容（screenplay_draft.md/outline.md/shots.json 皆空）")

    char_doc = _read_json(zf, "character.json") or {}
    char_name = ""
    if isinstance(char_doc, dict):
        char_name = str(char_doc.get("name") or "")

    package_json: Dict[str, Any] = {
        "package_id": manifest.get("package_id", "") if isinstance(manifest, dict) else "",
        "episode_id": (manifest.get("episode_id", "") if isinstance(manifest, dict) else "")
                      or (shots_raw[0].get("episode_id", "") if shots_raw and isinstance(shots_raw[0], dict) else ""),
        "verdict": manifest.get("verdict", "") if isinstance(manifest, dict) else "",
        "tier": manifest.get("tier", "") if isinstance(manifest, dict) else "",
        "direction": manifest.get("direction", "") if isinstance(manifest, dict) else "",
        "character_name": char_name,
        "beats": beats,
        "shots": shots,
        "locks": [],
    }
    missing = manifest.get("missing", []) if isinstance(manifest, dict) else []
    summary = {
        "package_id": package_json["package_id"],
        "episode_id": package_json["episode_id"],
        "shots": len(shots),
        "beats": len(beats),
        "has_screenplay": bool(screenplay),
        "has_outline": bool(outline),
        "character_name": char_name,
        "missing_files": len(missing) if isinstance(missing, list) else 0,
    }
    return {"premise_text": premise_text, "package_json": package_json, "summary": summary}
