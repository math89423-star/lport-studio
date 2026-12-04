"""资源拼分支: 方案包 + 本地原始素材 -> 直接产出可投流mp4.

分支规则:
  原创生成 -> workflow_run_package.py, 出 prompts/*-H3.json (视频生成提示词)
  资源拼   -> 本脚本, 出 videos/assembled_*.mp4 (可直接投流成片)

原理: OpenCV逐帧 + PIL烧字 (顶部hook花字 + 底部CTA条), 再ffmpeg转H264 faststart.
不用ffmpeg drawtext (静态ffmpeg无该filter), 中文字体用 Noto Sans CJK SC index=2.
"""
import argparse
import json
import os
import subprocess
import sys
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont
import imageio_ffmpeg
FF = imageio_ffmpeg.get_ffmpeg_exe()

LIB = Path("app/backend/data/libraries/投流素材库")
PLUGIN_DIR = Path(__file__).resolve().parent
# 字体候选：env → 插件自带（随 plugins 目录挂进容器，容器重建不丢）→ 系统路径。
# 容器内无 CJK 字体时 /api/touliu/run-traffic 直接 500；插件自带一份最稳。
FONT_CANDIDATES = [
    os.environ.get("SULI_AD_FONT", ""),
    str(PLUGIN_DIR / "assets" / "NotoSansCJK-Regular.ttc"),
    "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
    "/usr/share/fonts/truetype/noto/NotoSansCJK-Regular.ttc",
    "/app/data/libraries/fonts/NotoSansCJK-Regular.ttc",
]
FONT_IDX_SC = 2  # 0 JP 1 KR 2 SC 3 TC 4 HK
_FONT_PATH = next((p for p in FONT_CANDIDATES if p and Path(p).is_file()), "")

def load_font(size: int):
    if not _FONT_PATH:
        raise RuntimeError("找不到中文字体：把 NotoSansCJK-Regular.ttc 放进 %s/assets/ 或设 SULI_AD_FONT" % PLUGIN_DIR)
    return ImageFont.truetype(_FONT_PATH, size, index=FONT_IDX_SC)

FONT_HOOK = load_font(58)
FONT_CTA = load_font(46)
FONT_MOUNT = load_font(30)
FONT_HB = load_font(34)
FONT_HB_S = load_font(21)
FONT_COIN = load_font(30)

# 成片画布：投流档统一 9:16 竖版（命名规则里的 720x1280）
CANVAS_W, CANVAS_H = 720, 1280

def _wrap(text: str, font, draw, max_w: int, limit: int = 2):
    """按像素宽贪心换行（中文逐字），超 limit 截断加…。"""
    lines, cur = [], ""
    for ch in (text or ""):
        if draw.textlength(cur + ch, font=font) <= max_w:
            cur += ch
        else:
            lines.append(cur)
            cur = ch
            if len(lines) == limit:
                cur = cur[:-1] + "…" if cur else "…"
                break
    if cur and len(lines) < limit:
        lines.append(cur)
    return lines[:limit]

def fit_vertical(frame, W: int = CANVAS_W, H: int = CANVAS_H):
    """横屏/异形素材转 9:16：背景铺满+高斯模糊压暗，前景等比缩到宽居中偏上。
    横屏素材成片统一 720x1280，与文件名/投放位一致。"""
    fh, fw = frame.shape[:2]
    if (fw, fh) == (W, H):
        return frame
    scale = max(W / fw, H / fh)
    bg = cv2.resize(frame, (max(W, int(fw * scale) + 2), max(H, int(fh * scale) + 2)),
                    interpolation=cv2.INTER_AREA)
    bh, bw = bg.shape[:2]
    x0, y0 = max(0, (bw - W) // 2), max(0, (bh - H) // 2)
    bg = bg[y0:y0 + H, x0:x0 + W].copy()
    bg = cv2.GaussianBlur(bg, (0, 0), 26)
    bg = (bg.astype(np.float32) * 0.5).astype(np.uint8)
    s2 = W / fw
    fg = cv2.resize(frame, (W, max(1, int(round(fh * s2)))), interpolation=cv2.INTER_AREA)
    fh2 = fg.shape[0]
    if fh2 > H:
        fg, fh2 = fg[:H], H
    top = max(0, (H - fh2) // 2 - 40)
    bg[top:top + fh2, 0:W] = fg
    return bg


def _hb_layer(scale: float, label: str = "红包", sub: str = "立即领取"):
    """红包角标（RGBA，可按 scale 缩放做弹出/呼吸动画）。"""
    w, h = 186, 96
    L = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(L)
    d.rounded_rectangle([1, 1, w - 2, h - 2], radius=20, fill=(214, 38, 38, 238),
                        outline=(255, 206, 92, 255), width=4)
    # 信封口 : 顶部两道金线
    d.line([(18, 16), (w // 2, 40), (w - 18, 16)], fill=(255, 206, 92, 255), width=4)
    cx, cy, r = 46, h // 2 + 6, 27
    d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=(255, 198, 60, 255), outline=(176, 116, 24, 255), width=3)
    d.text((cx, cy), "¥", font=FONT_COIN, fill=(150, 34, 8, 255), anchor="mm")
    d.text((82, cy - 16), label, font=FONT_HB, fill=(255, 255, 255, 255), anchor="lm")
    d.text((84, cy + 18), sub, font=FONT_HB_S, fill=(255, 232, 176, 255), anchor="lm")
    if abs(scale - 1.0) > 0.01:
        L = L.resize((max(1, int(w * scale)), max(1, int(h * scale))), Image.LANCZOS)
    return L


def overlay_frame(bgr, hook: str, cta: str, mount: str = "", t_sec: float = 0.0):
    h, w = bgr.shape[:2]
    # 半透明黑条
    overlay = bgr.copy()
    cv2.rectangle(overlay, (0, 0), (w, 150), (0, 0, 0), -1)
    cv2.rectangle(overlay, (0, h - 170), (w, h), (0, 0, 0), -1)
    cv2.addWeighted(overlay, 0.55, bgr, 0.45, 0, bgr)
    # PIL烧字
    rgb = cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB)
    pil = Image.fromarray(rgb)
    d = ImageDraw.Draw(pil)
    # 顶部hook居中（自动换行≤2行）
    for i, line in enumerate(_wrap(hook, FONT_HOOK, d, w - 40)):
        d.text((w // 2, 48 + i * 58), line, font=FONT_HOOK, fill=(255, 255, 255),
               anchor="mm", stroke_width=2, stroke_fill=(0, 0, 0))
    # 底部CTA居中黄色
    d.text((w // 2, h - 100), cta, font=FONT_CTA, fill=(255, 255, 0),
           anchor="mm", stroke_width=2, stroke_fill=(0, 0, 0))
    if mount:
        d.text((w // 2, h - 40), mount, font=FONT_MOUNT, fill=(255, 255, 255),
               anchor="mm", stroke_width=1, stroke_fill=(0, 0, 0))
    # 红包角标：文案里出现「红包」就画——0.4s 内弹出，之后呼吸；CTA 条上方右侧
    if "红包" in "%s%s%s" % (hook or "", cta or "", mount or ""):
        if t_sec < 0.42:
            k = t_sec / 0.42
            scale = 0.55 + 0.55 * (1 - (1 - k) ** 3)     # ease-out 弹出
        else:
            import math
            scale = 1.0 + 0.05 * math.sin((t_sec - 0.42) * 2 * math.pi / 1.2)   # 呼吸
        batch = _hb_layer(scale)
        bw2, bh2 = batch.size
        px, py = w - bw2 - 20, h - 170 - bh2 - 14
        pil_rgba = pil.convert("RGBA")
        pil_rgba.alpha_composite(batch, (max(0, px), max(0, py)))
        pil = pil_rgba.convert("RGB")
        d = ImageDraw.Draw(pil)
    return cv2.cvtColor(np.array(pil), cv2.COLOR_RGB2BGR)

def assemble_one(src_mp4: Path, hook: str, cta: str, dst_mp4: Path, t_sec: float = 10.0,
                 mount: str = "", start_s: float = 0.0, end_s=None):
    """start_s/end_s = 高光窗口（方案包按素材时长算的起止秒，见 Anime traffic._hl_window）。
    只在该窗口内取帧；窗口用完或读到末尾都回卷到 start_s（不是回 0，避免每次循环都跳回片头）。"""
    print(f"ASSEMBLE {src_mp4.name} hook[{hook}] cta[{cta}] mount[{mount}] "
          f"win[{start_s}→{end_s if end_s else '末'}] -> {dst_mp4.name}", flush=True)
    cap = cv2.VideoCapture(str(src_mp4))
    fps = cap.get(cv2.CAP_PROP_FPS) or 30.0
    W, H = CANVAS_W, CANVAS_H          # 统一 9:16 竖版成片
    total = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
    need = int(t_sec * 30)
    start_frame = max(0, int(round(float(start_s or 0.0) * fps)))
    if total and start_frame >= total - 1:      # 起点越界（素材变短/秒数算错）→ 回落到 0
        start_frame = 0
    win_frames = None
    if end_s:
        win_frames = max(1, int(round((float(end_s) - float(start_s or 0.0)) * fps)))
    cap.set(cv2.CAP_PROP_POS_FRAMES, start_frame)
    tmp = dst_mp4.with_suffix(".tmp.mp4")
    vw = cv2.VideoWriter(str(tmp), cv2.VideoWriter_fourcc(*"mp4v"), 30.0, (W, H))
    n = 0
    loops = 0
    read_in_win = 0
    while n < need:
        if win_frames and read_in_win >= win_frames:   # 窗口取满 → 回卷到窗口起点
            loops += 1
            cap.set(cv2.CAP_PROP_POS_FRAMES, start_frame)
            read_in_win = 0
        ok, frame = cap.read()
        if not ok:
            # 读到素材末尾：回卷到窗口起点继续（循环补帧），保证成片吃满计划时长。
            loops += 1
            cap.set(cv2.CAP_PROP_POS_FRAMES, start_frame)
            read_in_win = 0
            ok, frame = cap.read()
            if not ok:
                break
        read_in_win += 1
        frame = fit_vertical(frame, W, H)
        frame = overlay_frame(frame, hook, cta, mount, n / 30.0)
        vw.write(frame)
        n += 1
    cap.release()
    vw.release()
    assert tmp.exists() and tmp.stat().st_size > 0, "tmp写失败"
    # 转H264 faststart
    cmd = [FF, "-y", "-i", str(tmp), "-c:v", "libx264", "-preset", "veryfast",
           "-crf", "23", "-pix_fmt", "yuv420p", "-an", "-movflags", "+faststart", str(dst_mp4)]
    subprocess.run(cmd, check=True, capture_output=True)
    tmp.unlink(missing_ok=True)
    print(f"OK {dst_mp4.name} {dst_mp4.stat().st_size}B frames={n} {W}x{H} loops={loops}")

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--package", required=True)
    ap.add_argument("--outdir", default=str(LIB / "products"))   # 产物区（与 /api/touliu/run-traffic 同一落点）
    ap.add_argument("--prefix", default="assembled")
    ap.add_argument("--duration", type=float, default=10.0)
    args = ap.parse_args()
    pkg = json.loads(Path(args.package).read_text(encoding="utf-8"))
    outdir = Path(args.outdir)
    outdir.mkdir(parents=True, exist_ok=True)
    outs = []
    for r in pkg:
        src_rel = r.get("src_video", "")
        src = (LIB / src_rel) if not Path(src_rel).is_absolute() else Path(src_rel)
        if not src.exists():
            src = LIB / "videos" / Path(src_rel).name
        assert src.exists(), f"原始素材缺失: {src}"
        dst = outdir / f"{args.prefix}_{r.get('id','item')}.mp4"
        assemble_one(src, r.get("hook_cn",""), r.get("cta_cn",""), dst, args.duration,
                     mount=r.get("mount",""), start_s=r.get("start_s", 0.0), end_s=r.get("end_s"))
        cov = LIB / "covers" / (dst.stem + ".jpg")
        subprocess.run([FF, "-y", "-ss", "1.5", "-i", str(dst), "-vframes", "1", "-q:v", "3", str(cov)],
                       check=True, capture_output=True)
        outs.append(dst)
    print(f"ALL DONE {len(outs)}/{len(pkg)}")
    for o in outs:
        print(f" - {o}")

if __name__ == "__main__":
    main()
