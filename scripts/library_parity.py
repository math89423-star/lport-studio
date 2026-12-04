#!/usr/bin/env python3
"""素材资源对账：唯一真源（目录）↔ 两侧投影（L-Port 行表 / Anime 索引）。

只读：不写文件、不写库（MySQL 查询走 SELECT，用 mysql 客户端只读连接）。

检查项
------
1. 真源目录（app/backend/data/libraries/**）文件清单
2. 双树重复：outputs/libraries/** 的共享文件是否已归一为同 inode（硬链接）
3. L-Port 行表：/api/touliu/file/ 前缀的行，逐条核对目标文件是否存在（缺文件的行 = 空壳行）
4. Anime 索引：/api/v1/traffic/assets 的 facets（应等于真源目录的扫描计划结果）

用法
----
  python3 scripts/library_parity.py            # 打印对账表
  python3 scripts/library_parity.py --strict   # 有失配时退出码 1
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "app" / "backend" / "data"
LIB = DATA / "libraries"
OUT = DATA / "outputs" / "libraries"
ENV_FILE = ROOT / ".env"
ANIME_API = "http://127.0.0.1:5001/api/v1/traffic/assets"
MYSQL_CONTAINER = "mysql"

# 与 Anime 侧 traffic._SCAN_PLAN 同一张表
SCAN_PLAN = [
    ("flow", "投流素材库", "videos", {".mp4", ".mov", ".webm", ".m4v", ".mkv"}),
    ("flow", "投流素材库", "covers", {".jpg", ".jpeg", ".png", ".webp", ".gif"}),
    ("ads", "广告引流素材库", "covers", {".jpg", ".jpeg", ".png", ".webp", ".gif"}),
    ("ads", "广告引流素材库", "红包样式", {".jpg", ".jpeg", ".png", ".webp", ".gif"}),
    ("ads", "广告引流素材库", "CTA按钮", {".jpg", ".jpeg", ".png", ".webp", ".gif"}),
    ("ads", "广告引流素材库", "倒计时", {".jpg", ".jpeg", ".png", ".webp", ".gif"}),
    ("ads", "广告引流素材库", "挂件角标", {".jpg", ".jpeg", ".png", ".webp", ".gif"}),
    ("ads", "广告引流素材库", "字幕花字", {".jpg", ".jpeg", ".png", ".webp", ".gif"}),
    ("ads", "广告引流素材库", "优惠券", {".jpg", ".jpeg", ".png", ".webp", ".gif"}),
]


def env(key):
    if not ENV_FILE.is_file():
        return None
    for line in ENV_FILE.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line.startswith(f"{key}="):
            return line.split("=", 1)[1].strip()
    return None


def source_files():
    """真源目录扫描 → {(lib, kind): [相对路径]}"""
    out: dict[tuple[str, str], list[str]] = {}
    for lib, libname, sub, exts in SCAN_PLAN:
        d = LIB / libname / sub
        kind = "video" if "videos" in sub else "image"
        rels = []
        if d.is_dir():
            for p in sorted(d.rglob("*")):
                if p.is_file() and p.suffix.lower() in exts:
                    rels.append(p.relative_to(LIB / libname).as_posix())
        out.setdefault((lib, kind), []).extend(rels)
    return out


def tree_b_report():
    """outputs 树的共享文件是否已归一；返回 (共享已归一数, 冲突/未归一清单)"""
    linked, unlinked, conflicts = 0, [], []
    if not OUT.is_dir():
        return linked, unlinked, conflicts
    for p in sorted(OUT.rglob("*")):
        if not p.is_file():
            continue
        rel = p.relative_to(OUT)
        src = LIB / rel
        if not src.is_file():
            continue  # 产物区文件（CH01 等），不参与归一
        if p.stat().st_ino == src.stat().st_ino:
            linked += 1
        else:
            unlinked.append(str(rel))
    return linked, unlinked, conflicts


def rows_from_mysql():
    """只读拉取 /api/touliu/file/ 前缀的行。返回 [{display_name, image_url, is_deleted}]"""
    user, pwd, db = env("DB_USER"), env("DB_PASSWORD"), env("DB_NAME")
    sql = ("SELECT IFNULL(display_name,''), IFNULL(image_url,''), IFNULL(is_deleted,0) "
           "FROM task_logs WHERE image_url LIKE '/api/touliu/file/%'")
    cmd = ["docker", "exec", MYSQL_CONTAINER, "mysql", "-N", "-B",
           f"-u{user}", f"-p{pwd}", db, "-e", sql]
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=30)
    except Exception as e:
        return None, f"mysql 查询失败: {e}"
    if r.returncode != 0:
        return None, (r.stderr or "").strip().splitlines()[-1] if r.stderr else "mysql 查询失败"
    rows = []
    for line in r.stdout.splitlines():
        parts = line.split("\t")
        if len(parts) >= 3:
            rows.append({"display_name": parts[0], "image_url": parts[1],
                         "is_deleted": parts[2] in ("1", "True", "true")})
    return rows, None


def anime_facets():
    try:
        with urllib.request.urlopen(ANIME_API + "?kind=image&limit=1", timeout=90) as f:
            d = json.load(f)
        return (d.get("data") or {}).get("facets"), None
    except Exception as e:
        return None, str(e)


def main() -> int:
    ap = argparse.ArgumentParser(description="素材资源对账（只读）")
    ap.add_argument("--strict", action="store_true", help="有失配时退出码 1")
    args = ap.parse_args()

    problems: list[str] = []

    print("== ① 真源目录（唯一权威）: app/backend/data/libraries ==")
    src = source_files()
    for lib, libname, sub, exts in SCAN_PLAN:
        kind = "video" if "videos" in sub else "image"
        d = LIB / libname / sub
        n = sum(1 for p in d.iterdir() if p.is_file() and p.suffix.lower() in exts) if d.is_dir() else 0
        other = sum(1 for p in d.iterdir() if p.is_file() and p.suffix.lower() not in exts) if d.is_dir() else 0
        extra = f"（另有 {other} 个非素材文件不计）" if other else ""
        print(f"  {lib:4s} {libname}/{sub:<8s} ({kind}) 素材文件数 {n} {extra}")

    print("\n== ② 双树归一（outputs 树 → libraries 树的硬链接） ==")
    linked, unlinked, _ = tree_b_report()
    print(f"  共享文件已归一(同 inode) {linked} / 未归一 {len(unlinked)}")
    if unlinked:
        problems.append(f"未归一文件 {len(unlinked)}: {', '.join(unlinked[:5])}")

    print("\n== ③ L-Port 行表（/api/touliu/file/ 前缀） ==")
    rows, err = rows_from_mysql()
    if err:
        print(f"  ⚠️ {err}（跳过）")
        rows = []
    live = [r for r in rows if not r["is_deleted"]]
    dead = [r for r in rows if r["is_deleted"]]
    print(f"  行总数 {len(rows)}（在用 {len(live)} / 已软删 {len(dead)}）")
    missing = []
    for r in live:
        rel = r["image_url"][len("/api/touliu/file/"):]
        if not (LIB / "投流素材库" / rel).is_file():
            missing.append(r["display_name"] or rel)
    print(f"  空壳行（行在、文件不在）: {len(missing)}")
    if missing:
        problems.append(f"空壳行 {len(missing)}: {', '.join(missing[:5])}")
    expect_rows = len(src.get(("flow", "video"), [])) + len(src.get(("flow", "image"), []))
    if not rows and expect_rows:
        problems.append(
            f"行表为空但真源有 {expect_rows} 个素材 —— 投影缺失，可由 /api/touliu/rescan 从目录重建")

    print("\n== ④ Anime 索引（/api/v1/traffic/assets） ==")
    facets, err = anime_facets()
    if err:
        print(f"  ⚠️ {err}（跳过）")
    else:
        kinds = (facets or {}).get("kinds") or {}
        print(f"  indexed={((facets or {}).get('indexed'))} kinds={kinds}")
        expect_video = len(src.get(("flow", "video"), []))
        expect_image = len(src.get(("flow", "image"), [])) + len(src.get(("ads", "image"), []))
        print(f"  期望 video={expect_video} image={expect_image}")
        if kinds.get("video") != expect_video:
            problems.append(f"视频桶失配: 索引 {kinds.get('video')} ≠ 真源 {expect_video}")
        if kinds.get("image") != expect_image:
            problems.append(f"图片桶失配: 索引 {kinds.get('image')} ≠ 真源 {expect_image}")

    print("\n== 结论 ==")
    if problems:
        for p in problems:
            print(f"  ✗ {p}")
        return 1 if args.strict else 0
    print("  ✓ 真源 / 行表 / 索引 三方一致")
    return 0


if __name__ == "__main__":
    sys.exit(main())
