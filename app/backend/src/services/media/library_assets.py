# backend/app/services/media/library_assets.py
"""素材库唯一真源：**目录里的文件**。没有数据库投影 —— `task_logs` 不再承担素材行。

规则：
1. 真源只有一处：`app/backend/data/libraries/{投流素材库,…}`；
   页面、Anime、统计全部从这里直接读，不做行表镜像。
2. `SCAN_PLAN` 与 Anime 侧 `backend/app/api/traffic.py::_SCAN_PLAN` 是**同一张表**
   （两侧各自持有副本，`scripts/library_parity.py` 负责校验一致性）。
3. 不做排除：视频读视频文件，图像读图像文件夹；改名/删除/新增走对应接口。
4. 删除 = 移入库内回收站 `libraries/_trash/<时间戳>/`，不做不可逆删除；
   回收站目录不在扫描计划内，因此不会出现在素材清单里。
"""

from __future__ import annotations

import shutil
import time
from pathlib import Path

SRC_DIR = Path(__file__).resolve().parents[2]        # .../src
BACKEND_DIR = SRC_DIR.parent                          # 宿主 app/backend；容器 /app
LIBS_DIR = BACKEND_DIR / "data" / "libraries"
LIB_ROOTS = {
    "flow": LIBS_DIR / "投流素材库",
    "ads": LIBS_DIR / "广告引流素材库",
}
TRASH_DIR = LIBS_DIR / "_trash"

# 唯一真源目录（历史调用点保持兼容）
LIB = LIB_ROOTS["flow"]
ADS_LIB = LIB_ROOTS["ads"]

# 产物区：投流成片（run-traffic 输出）落 `投流素材库/products/`。
# **刻意不进 SCAN_PLAN** —— 产物不是素材：进桶会让「视频资源」计数把成片算进去，
# 成片还会被 run-traffic 的源池 glob 捡去二次拼装（见 memory/domain/ASSET_LIBRARY_SSOT.md §2）。
PRODUCTS_SUB = "products"

URL_PREFIX = "/api/touliu/file/"
VIDEO_EXTS = (".mp4", ".mov", ".webm", ".m4v", ".mkv")
IMAGE_EXTS = (".jpg", ".jpeg", ".png", ".webp", ".gif")

# 库 → 子目录 → 素材种类。与 Anime traffic._SCAN_PLAN 同步，改这里要同步改那边。
SCAN_PLAN = [
    ("flow", "videos", "video"),
    ("flow", "covers", "image"),
    ("ads", "covers", "image"),
    ("ads", "红包样式", "image"),
    ("ads", "CTA按钮", "image"),
    ("ads", "倒计时", "image"),
    ("ads", "挂件角标", "image"),
    ("ads", "字幕花字", "image"),
    ("ads", "优惠券", "image"),
]

def _exts_of(kind):
    return VIDEO_EXTS if kind == "video" else IMAGE_EXTS


def _safe_rel(rel):
    """库内相对路径校验：禁绝对路径、禁 .. 、禁产物目录。返回规范化 rel 或 None。"""
    rel = (rel or "").strip().lstrip("/")
    if not rel or ".." in Path(rel).parts:
        return None
    return rel


def resolve(lib, rel):
    """(lib, rel) → 绝对路径；非法或越界返回 None（含 products 排除）。"""
    root = LIB_ROOTS.get(lib)
    rel = _safe_rel(rel)
    if root is None or rel is None:
        return None
    p = (root / rel).resolve()
    try:
        if root.resolve() not in p.parents:
            return None
    except OSError:
        return None
    return p


def _entry(lib, root, p):
    rel = p.relative_to(root).as_posix()
    ext = p.suffix.lower()
    kind = "video" if ext in VIDEO_EXTS else "image"
    stem = p.stem
    try:
        st = p.stat()
        size, mtime = st.st_size, int(st.st_mtime)
    except OSError:
        size, mtime = 0, 0
    thumb = None
    if kind == "video":
        for cand in ("covers",):
            for e in IMAGE_EXTS:
                c = root / cand / f"{stem}{e}"
                if c.is_file():
                    thumb = f"{URL_PREFIX}{cand}/{c.name}"
                    break
            if thumb:
                break
    return {
        "id": f"{lib}/{rel}",
        "lib": lib,
        "rel": rel,
        "name": p.name,
        "stem": stem,
        "sub": Path(rel).parent.as_posix() if "/" in rel else "",
        "kind": kind,
        "size": size,
        "mtime": mtime,
        "url": f"{URL_PREFIX}{lib_path_url(lib, rel)}",
        "thumb": thumb,
    }


def lib_path_url(lib, rel):
    """素材 URL 里的路径部分：flow 库直接 rel；ads 库加前缀 ads/ 以区分（见 serve_file）。"""
    return rel if lib == "flow" else f"ads/{rel}"


def list_assets(lib=None, kind=None, q=None):
    """目录直读：返回 {items, counts, plan}。条目按 库/子目录/文件名 排序。"""
    items = []
    for lb, sub, kd in SCAN_PLAN:
        if lib and lb != lib:
            continue
        if kind and kd != kind:
            continue
        d = LIB_ROOTS[lb] / sub
        if not d.is_dir():
            continue
        for p in sorted(d.iterdir()):
            if not p.is_file() or p.suffix.lower() not in _exts_of(kd):
                continue
            e = _entry(lb, LIB_ROOTS[lb], p)
            if q and q.lower() not in e["name"].lower():
                continue
            items.append(e)
    counts = {"video": 0, "image": 0}
    for lb, sub, kd in SCAN_PLAN:
        d = LIB_ROOTS[lb] / sub
        if not d.is_dir():
            continue
        counts[kd] += sum(
            1 for p in d.iterdir()
            if p.is_file() and p.suffix.lower() in _exts_of(kd))
    return {"items": items, "counts": counts, "plan": [
        {"lib": lb, "sub": sub, "kind": kd} for lb, sub, kd in SCAN_PLAN]}


def products_dir(lib: str = "flow") -> Path:
    """产物区目录（不存在也要返回路径，调用方负责 mkdir）。"""
    return LIB_ROOTS.get(lib, LIB) / PRODUCTS_SUB


def list_products(lib: str = "flow", q=None):
    """产物区直读（递归）。条目形状与 list_assets 一致，复用 _entry（含 covers 缩略图）。
    默认按 mtime 倒序：刚出的成片在最前。"""
    root = LIB_ROOTS.get(lib)
    if root is None:
        return {"items": [], "count": 0, "dir": ""}
    d = root / PRODUCTS_SUB
    items = []
    if d.is_dir():
        for p in sorted(d.rglob("*")):
            if not p.is_file() or p.suffix.lower() not in (VIDEO_EXTS + IMAGE_EXTS):
                continue
            # 渲染中断留下的 .tmp.mp4（backend 被重启时会漏下）：不进产物列表
            if ".tmp." in p.name or p.name.endswith(".tmp"):
                continue
            e = _entry(lib, root, p)
            if q and q.lower() not in e["name"].lower():
                continue
            items.append(e)
    items.sort(key=lambda e: e.get("mtime", 0), reverse=True)
    return {"items": items, "count": len(items), "dir": f"{root.name}/{PRODUCTS_SUB}"}


def save_upload(lib, sub, filename, stream):
    """新增：把上传流落到 库/子目录 下。返回落盘条目；目标必须命中扫描计划。"""
    if (lib, sub) not in {(lb, sb) for lb, sb, _ in SCAN_PLAN}:
        raise ValueError(f"目标不在素材计划内: {lib}/{sub}")
    name = Path(filename or "").name
    if not name or name.startswith("."):
        raise ValueError("非法文件名")
    kind = next(kd for lb, sb, kd in SCAN_PLAN if (lb, sb) == (lib, sub))
    if Path(name).suffix.lower() not in _exts_of(kind):
        raise ValueError(f"{sub} 只收 {kind} 文件（{'/'.join(_exts_of(kind))}）")
    d = LIB_ROOTS[lib] / sub
    d.mkdir(parents=True, exist_ok=True)
    dst = d / name
    if dst.exists():
        stem, ext = dst.stem, dst.suffix
        dst = d / f"{stem}_{time.strftime('%Y%m%d_%H%M%S')}{ext}"
    with dst.open("wb") as f:
        shutil.copyfileobj(stream, f)
    return _entry(lib, LIB_ROOTS[lib], dst)


def move_to_trash(lib, rel):
    """删除：移入库内回收站（可恢复）。返回回收站内相对路径。"""
    p = resolve(lib, rel)
    if p is None or not p.is_file():
        raise FileNotFoundError(rel)
    stamp = time.strftime("%Y%m%d-%H%M%S")
    dst = TRASH_DIR / stamp / lib / Path(rel)
    dst.parent.mkdir(parents=True, exist_ok=True)
    if dst.exists():
        dst = dst.with_name(f"{dst.stem}_{int(time.time() % 100000)}{dst.suffix}")
    shutil.move(str(p), str(dst))
    return str(dst.relative_to(LIBS_DIR))


def move_dir_to_trash(lib, rel):
    """删除目录：移入库内回收站（可恢复）。返回回收站内相对路径。"""
    p = resolve(lib, rel)
    if p is None or not p.is_dir():
        raise FileNotFoundError(rel)
    stamp = time.strftime("%Y%m%d-%H%M%S")
    dst = TRASH_DIR / stamp / lib / Path(rel)
    dst.parent.mkdir(parents=True, exist_ok=True)
    if dst.exists():
        dst = dst.with_name(f"{dst.name}_{int(time.time() % 100000)}")
    shutil.move(str(p), str(dst))
    return str(dst.relative_to(LIBS_DIR))


def rename(lib, rel, new_name):
    """改名：库内改名，保持扩展名与所在子目录；重名拒绝。返回新条目。"""
    p = resolve(lib, rel)
    if p is None or not p.is_file():
        raise FileNotFoundError(rel)
    new_name = Path(new_name or "").name.strip()
    if not new_name or "/" in new_name or "\\" in new_name or new_name.startswith("."):
        raise ValueError("非法文件名")
    if Path(new_name).suffix.lower() != p.suffix.lower():
        raise ValueError("不许改扩展名")
    dst = p.parent / new_name
    if dst.exists() and dst != p:
        raise ValueError("同名文件已存在")
    p.rename(dst)
    return _entry(lib, LIB_ROOTS[lib], dst)
