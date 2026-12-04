#!/usr/bin/env python3
"""SoM 分割 worker（跑在 lport-sam 环境，被后端子进程调用，退出即释放显存）。

stdin:  JSON {image: 原图绝对路径, panel: 拼图输出绝对路径,
               max_side: 分割用长边(默认1024), panel_side: 拼图长边(默认1600),
               points: 每边提示点数(默认16), max_masks: 最多保留(默认40)}
stdout: 单行 JSON {model_w, model_h, masks: [{id,x,y,w,h,area}]}
                 x/y/w/h 为拼图 px。失败时 exit!=0，原因写 stderr。
"""

import json
import os
import sys


def fail(msg: str) -> int:
    print(f"[som-worker] {msg}", file=sys.stderr)
    return 1


def main() -> int:
    try:
        req = json.loads(sys.stdin.read() or "{}")
    except Exception as e:
        return fail(f"输入解析失败: {e}")
    image = req.get("image", "")
    panel_out = req.get("panel", "")
    if not image or not os.path.isfile(image):
        return fail(f"原图不存在: {image}")
    if not panel_out:
        return fail("缺少 panel 输出路径")

    max_side = int(req.get("max_side", 1024))
    panel_side = int(req.get("panel_side", 1600))
    points = int(req.get("points", 16))
    max_masks = int(req.get("max_masks", 40))

    import cv2
    import numpy as np
    import torch
    from mobile_sam import SamAutomaticMaskGenerator, sam_model_registry

    weights = os.environ.get("LPORT_MOBILE_SAM", "")
    if not weights or not os.path.isfile(weights):
        here = os.path.dirname(os.path.abspath(__file__))
        weights = os.path.join(here, "mobile_sam.pt")
    if not os.path.isfile(weights):
        return fail(f"分割权重缺失: {weights}")

    bgr = cv2.imread(image, cv2.IMREAD_COLOR)
    if bgr is None:
        return fail("原图解码失败")
    H, W = bgr.shape[:2]

    s = min(1.0, max_side / max(H, W))
    seg_bgr = cv2.resize(bgr, (round(W * s), round(H * s))) if s < 1.0 else bgr
    rgb = cv2.cvtColor(seg_bgr, cv2.COLOR_BGR2RGB)

    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    try:
        model = sam_model_registry["vit_t"](checkpoint=weights)
        model.to(device=device)
        model.eval()
    except Exception:
        device = torch.device("cpu")
        model = sam_model_registry["vit_t"](checkpoint=weights)
        model.to(device=device)
        model.eval()
    gen = SamAutomaticMaskGenerator(model, points_per_side=points)
    with torch.no_grad():
        masks = gen.generate(rgb)
    sh, sw = rgb.shape[:2]
    total = sh * sw
    kept = [m for m in masks if 0.002 * total < m["area"] < 0.9 * total]
    kept.sort(key=lambda m: -m["area"])
    kept = kept[:max_masks]

    ps = min(1.0, panel_side / max(H, W))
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

    os.makedirs(os.path.dirname(panel_out), exist_ok=True)
    cv2.imwrite(panel_out, panel)
    print(json.dumps({"model_w": pw, "model_h": ph, "masks": out}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
