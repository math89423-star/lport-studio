"""SoM 分割服务（独立容器，GPU 可选，CPU 可跑）。

POST /segment {"image_ref": "/api/generate/image/pipeline_uploads/xxx.png"}
→ {"panel_url","model_w","model_h","masks":[{id,x,y,w,h,area}]}
与后端共享 outputs 卷（只读原图，写拼图到同卷 pipeline_uploads/）。

GET /health → {"ok": true}
"""

import hashlib
import json
import os
import sys
from pathlib import Path

from fastapi import FastAPI
from pydantic import BaseModel

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

app = FastAPI(title="lport-som")

OUTPUTS = os.environ.get("SOM_OUTPUTS", "/app/data/outputs")
WEIGHTS = os.environ.get(
    "LPORT_MOBILE_SAM",
    os.path.join(os.path.dirname(os.path.abspath(__file__)), "mobile_sam.pt"),
)

_SAM = None


class SegmentReq(BaseModel):
    image_ref: str = ""


def _resolve(image_ref: str) -> str:
    if image_ref.startswith("/api/generate/image/"):
        p = os.path.join(OUTPUTS, image_ref[len("/api/generate/image/"):])
        if not os.path.isfile(p):
            raise ValueError(f"原图不存在: {image_ref}")
        return p
    if os.path.isfile(image_ref):
        return image_ref
    raise ValueError(f"不支持的 image_ref: {image_ref[:80]}")


def _load():
    global _SAM
    if _SAM is not None:
        return _SAM
    import torch
    from mobile_sam import SamAutomaticMaskGenerator, sam_model_registry

    if not os.path.isfile(WEIGHTS):
        raise RuntimeError(f"分割权重缺失: {WEIGHTS}")
    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    try:
        model = sam_model_registry["vit_t"](checkpoint=WEIGHTS)
        model.to(device=device)
        model.eval()
    except Exception:
        device = torch.device("cpu")
        model = sam_model_registry["vit_t"](checkpoint=WEIGHTS)
        model.to(device=device)
        model.eval()
    _SAM = (SamAutomaticMaskGenerator(model, points_per_side=16), device)
    return _SAM


@app.get("/health")
def health():
    return {"ok": True}


@app.post("/segment")
def segment(req: SegmentReq):
    import cv2
    import numpy as np
    import torch

    src = _resolve(req.image_ref)
    bgr = cv2.imread(src, cv2.IMREAD_COLOR)
    if bgr is None:
        return {"error": "原图解码失败"}
    H, W = bgr.shape[:2]

    s = min(1.0, 1024 / max(H, W))
    seg_bgr = cv2.resize(bgr, (round(W * s), round(H * s))) if s < 1.0 else bgr
    rgb = cv2.cvtColor(seg_bgr, cv2.COLOR_BGR2RGB)

    gen, _device = _load()
    with torch.no_grad():
        masks = gen.generate(rgb)
    sh, sw = rgb.shape[:2]
    total = sh * sw
    kept = [m for m in masks if 0.002 * total < m["area"] < 0.9 * total]
    kept.sort(key=lambda m: -m["area"])
    kept = kept[:40]

    ps = min(1.0, 1600 / max(H, W))
    pw, ph = round(W * ps), round(H * ps)
    panel = cv2.resize(bgr, (pw, ph)) if ps < 1.0 else bgr.copy()

    rng = np.random.default_rng(7)
    out = []
    for i, m in enumerate(kept):
        segm = m["segmentation"]
        kx, ky = pw / sw, ph / sh
        x, y, w, h = m["bbox"]
        bx, by, bw, bh = x * kx, y * ky, w * kx, h * ky
        color = (rng.random(3) * 255).astype(np.uint8)
        tint = np.zeros_like(panel)
        big = cv2.resize(segm.astype(np.uint8) * 255, (pw, ph)) > 127
        tint[big] = color
        panel = cv2.addWeighted(panel, 1.0, tint, 0.35, 0)
        cx, cy = int(bx + bw / 2), int(by + bh / 2)
        cv2.circle(panel, (cx, cy), 14, (0, 0, 0), -1)
        cv2.putText(panel, str(i), (cx - 8, cy + 6),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.6, (255, 255, 255), 2)
        out.append({"id": i, "x": round(bx), "y": round(by),
                    "w": round(bw), "h": round(bh),
                    "area": round(m["area"] / total, 4)})

    digest = hashlib.md5(req.image_ref.encode()).hexdigest()[:10]
    fname = f"som_{digest}.png"
    fpath = os.path.join(OUTPUTS, "pipeline_uploads", fname)
    os.makedirs(os.path.dirname(fpath), exist_ok=True)
    cv2.imwrite(fpath, panel)
    return {
        "panel_url": f"/api/generate/image/pipeline_uploads/{fname}",
        "model_w": pw, "model_h": ph, "masks": out,
    }


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host="0.0.0.0", port=int(os.environ.get("PORT", "8001")))
