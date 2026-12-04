#!/usr/bin/env python3
"""广告素材双树归一：把 outputs 树的素材文件变成 libraries 树同名文件的硬链接。

背景
----
同一个素材存在两条访问路径：
  * Anime 侧 traffic 扫描：app/backend/data/libraries/<库>/<子目录>/<文件>
  * L-Port /api/generate/image/...：app/backend/data/outputs/libraries/<库>/<子目录>/<文件>
两棵树各存一份**拷贝**，于是任一侧改名/编辑/删除只影响一棵树 —— 2026-10-15
「covers 被删、索引与行表各自为政」就是这样长出来的。

做法
----
硬链接（same inode）：两条路径指向同一份物理内容，内容不可能再分叉；
删除其中一条路径不会带走内容（inode 仍被另一条引用）。文件本体永远以
libraries 树为准，outputs 树只保留访问路径。

用法
----
  python3 scripts/library_dedupe.py            # 体检：只报告，不写盘
  python3 scripts/library_dedupe.py --apply    # 执行：幂等，可重复跑
退出码：0 = 无冲突；1 = 存在内容冲突（需人工裁定）
"""

from __future__ import annotations

import argparse
import hashlib
import os
import sys
from pathlib import Path

BACKEND_DATA = Path(__file__).resolve().parents[1] / "app" / "backend" / "data"
LIB_ROOT = BACKEND_DATA / "libraries"
OUT_ROOT = BACKEND_DATA / "outputs" / "libraries"


def sha256(p: Path) -> str:
    h = hashlib.sha256()
    with p.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def main() -> int:
    ap = argparse.ArgumentParser(description="广告素材双树硬链接归一")
    ap.add_argument("--apply", action="store_true", help="执行替换（缺省只体检）")
    args = ap.parse_args()

    if not LIB_ROOT.is_dir() or not OUT_ROOT.is_dir():
        print(f"目录缺失: {LIB_ROOT} / {OUT_ROOT}", file=sys.stderr)
        return 1

    linked = same = missing_src = conflict = 0
    conflicts: list[str] = []

    for out_path in sorted(OUT_ROOT.rglob("*")):
        if not out_path.is_file():
            continue
        rel = out_path.relative_to(OUT_ROOT)
        src = LIB_ROOT / rel
        if not src.is_file():
            missing_src += 1
            print(f"  源树缺失（保留 outputs 侧，不处理）: {rel}")
            continue
        try:
            same_inode = out_path.stat().st_ino == src.stat().st_ino
        except OSError:
            same_inode = False
        if same_inode:
            same += 1
            continue
        if sha256(out_path) != sha256(src):
            conflict += 1
            conflicts.append(str(rel))
            print(f"  ⚠️ 内容不一致（需人工裁定）: {rel}")
            continue
        if not args.apply:
            linked += 1
            print(f"  待归一: {rel}")
            continue
        tmp = out_path.with_name(out_path.name + ".dedupe-tmp")
        if tmp.exists():
            tmp.unlink()
        os.link(src, tmp)          # 同 inode 新路径
        os.replace(tmp, out_path)  # 原子替换旧拷贝
        linked += 1
        print(f"  已归一: {rel}")

    mode = "apply" if args.apply else "dry-run"
    print(f"\n[{mode}] 同 inode {same} / {'已归一' if args.apply else '待归一'} {linked} / "
          f"源树缺失 {missing_src} / 冲突 {conflict}")
    if conflicts:
        print("冲突清单: " + ", ".join(conflicts))
    return 1 if conflict else 0


if __name__ == "__main__":
    raise SystemExit(main())
