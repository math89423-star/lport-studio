"""Single image sheet runner: global -> bbox crops -> detail VLM -> merge.
No schema change. No DB write. Output JSON under backend/data/outputs/character_sheet/.
"""
from __future__ import annotations
import asyncio
import base64
import io
import json
import re
import sys
import uuid
from pathlib import Path
from typing import Any, Dict

from PIL import Image

REPO_ROOT = Path(__file__).resolve().parents[6]
BACKEND_ROOT = REPO_ROOT / "app" / "backend"
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))
if str(REPO_ROOT / "app" / "plugins") not in sys.path:
    sys.path.insert(0, str(REPO_ROOT / "app" / "plugins"))

OUT_DIR = BACKEND_ROOT / "data" / "outputs" / "character_sheet"
OUT_DIR.mkdir(parents=True, exist_ok=True)

HEAD_PROMPT = """Look at this head crop. Return JSON only, no explanation. Fill unknown if unseen:
{"hair_base_color":"", "hair_length":"", "hair_style":"", "parting":"",
"bangs_type":"", "bangs_flow":"", "bangs_length":"",
"highlight_color":"", "highlight_placement":"", "highlight_technique":"",
"braid_type":"", "braid_position":"", "hair_accessory":"", "accessory_position":"",
"confidence":"high/low"}"""

OUTFIT_PROMPT = """Look at this torso crop. Return JSON only, no explanation. Fill unknown if unseen:
{"layers":[{"category":"top/bottom/onepiece/outer/socks/shoes", "garment":"",
"collar":"", "sleeves":"", "hem":"", "material":"", "pattern":"", "closure":""}],
"palette":"", "confidence":"high/low"}"""

FEET_PROMPT = """Look at this feet crop. Return JSON only, no explanation:
{"socks":"", "shoes":"", "confidence":"high/low"}"""

BBOX_SYS = "You are a crop assistant. Image size {w}x{h}. For desc [{desc}] output JSON only."


def _clean_json(text: str) -> Dict[str, Any]:
    t = re.sub(r"```(?:json)?\s*\n?", "", text).replace("```", "").strip()
    try:
        return json.loads(t)
    except Exception:
        return {"_raw": text[:2000]}


def run_single_image_sheet(image_path: str, llm_config_id: str = "", task_mode: str = "general") -> Dict[str, Any]:
    from functional.visual_blueprint_system.vision_blueprint.core.image_processor import ImageProcessor
    from functional.common.llm.llm_client import LLMClient

    client = LLMClient()
    llm_config = client.get_llm_config_from_db(llm_config_id)
    sheet_id = uuid.uuid4().hex[:8]

    from functional.visual_blueprint_system.vision_blueprint.plugin import VisionBlueprintPlugin
    plugin = VisionBlueprintPlugin()
    global_out = asyncio.run(plugin.execute({
        "image_path": image_path,
        "llm_config_id": llm_config_id,
        "task_mode": task_mode,
        "language": "zh",
        "strict_face_guard": True,
        "allow_style_abstraction": True,
        "enable_image_resize": False,
        "enable_post_check": True,
        "requested_max_tokens": None,
        "skill_tier": "auto",
    }, {}))
    ir = global_out.get("visual_blueprint") or {}

    proc = ImageProcessor()
    image_b64, image_mime = proc.encode_image(image_path)
    with Image.open(image_path) as im:
        im.load()
        w, h = im.size
        rgb = im.convert("RGB")

    parts: Dict[str, Any] = {}
    crops: Dict[str, str] = {}
    jobs = [
        ("head", "head hair area", HEAD_PROMPT),
        ("outfit", "torso clothing area", OUTFIT_PROMPT),
        ("feet", "feet socks shoes area", FEET_PROMPT),
    ]
    for key, desc, prompt in jobs:
        sys_p = BBOX_SYS.format(w=w, h=h, desc=desc)
        try:
            text, _ = asyncio.run(client.call_api(
                llm_config=llm_config, system_prompt=sys_p, user_prompt=desc,
                requested_max_tokens=512, image_base64=image_b64,
                image_mime=image_mime, json_mode=True))
        except Exception as e:
            parts[key] = {"error": "bbox VLM failed: " + str(e)}
            continue
        box = _clean_json(text or "")
        x, y, bw, bh = int(box.get("x", -1)), int(box.get("y", -1)), int(box.get("width", -1)), int(box.get("height", -1))
        if x < 0 or bw <= 0:
            parts[key] = {"bbox": box, "detail": {"confidence": "unknown"}}
            continue
        x1, y1 = min(w, x + bw), min(h, y + bh)
        crop = rgb.crop((max(0, x), max(0, y), x1, y1))
        crop_path = OUT_DIR / (sheet_id + "_" + key + ".jpg")
        crop.save(crop_path, "JPEG", quality=90)
        crops[key] = str(crop_path)
        buf = io.BytesIO()
        crop.save(buf, format="JPEG", quality=90)
        cb64 = base64.b64encode(buf.getvalue()).decode()
        try:
            dtext, _ = asyncio.run(client.call_api(
                llm_config=llm_config,
                system_prompt="Character design splitter. Open vocab. Unknown if unseen. JSON only.",
                user_prompt=prompt, requested_max_tokens=1024,
                image_base64=cb64, image_mime="image/jpeg", json_mode=True))
        except Exception as e:
            parts[key] = {"bbox": box, "crop": str(crop_path), "error": "detail VLM failed: " + str(e)}
            continue
        parts[key] = {"bbox": box, "crop": str(crop_path), "detail": _clean_json(dtext or "")}

    sheet = {
        "sheet_id": sheet_id,
        "source_image": image_path,
        "global_ir": {
            "panoramic": (ir.get("panoramic_narrative") or {}),
            "dimensions": (ir.get("dimension_narratives") or {}),
            "fact_card": (ir.get("fact_card") or {}),
            "key_concepts": (ir.get("key_concepts") or []),
        },
        "parts": parts,
        "crops": crops,
    }
    out_path = OUT_DIR / ("character_sheet_" + sheet_id + ".json")
    out_path.write_text(json.dumps(sheet, ensure_ascii=False, indent=2), encoding="utf-8")
    return {"sheet_id": sheet_id, "path": str(out_path), "parts_keys": list(parts.keys())}


if __name__ == "__main__":
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("--image", required=True)
    ap.add_argument("--llm-config", default="")
    args = ap.parse_args()
    print(json.dumps(run_single_image_sheet(args.image, args.llm_config), ensure_ascii=False, indent=2))
