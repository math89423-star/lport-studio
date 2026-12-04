"""通用第一截 workflow: 方案包 -> h3_prompt 节点批量 -> 每条投流视频生成提示词.

正确流程(演示重点):
  anime 和 L-Port 看同一个素材库 (app/backend/data/libraries/投流素材库/)
  输入: packages/方案包.json (title/hook_cn/cta_cn/image_prompt_en + src_video)
  点击运行: 本脚本 (走 H3PromptPlugin.execute, 确定性渲染, 无LLM/无DB)
  输出: prompts/<方案包>-H3.json (每条含 title/hook_cn/cta_cn/src_video/h3_prompt/h3_report)

跑法:
  PYTHONPATH=app/plugins python app/plugins/functional/h3_prompt/workflow_run_package.py \
    --package app/backend/data/libraries/投流素材库/packages/DEMO-6-投流方案包.json \
    --out app/backend/data/libraries/投流素材库/prompts/DEMO-6-H3-8s.json
"""
import argparse
import asyncio
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
# ROOT = L-Port-Comfy/
sys.path.insert(0, str(ROOT / "app" / "plugins"))

from functional.h3_prompt.plugin import H3PromptPlugin


async def run_package(src: Path, dst: Path, aspect: str = "3:4", duration_s: int = 8):
    items = json.loads(src.read_text(encoding="utf-8"))
    assert isinstance(items, list) and len(items) > 0, f"方案包须为非空数组: {src}"
    plugin = H3PromptPlugin()
    out = []
    for r in items:
        result = await plugin.execute({
            "title": r.get("title", ""),
            "look_en": r.get("image_prompt_en", ""),
            "hook_cn": f"{r.get('hook_cn','')}",
            "cta_cn": f"{r.get('cta_cn','')}",
            "aspect": aspect,
            "duration_s": duration_s,
        }, {})
        out.append({
            "id": r.get("id", ""),
            "title": r.get("title", ""),
            "hook_cn": r.get("hook_cn", ""),
            "cta_cn": r.get("cta_cn", ""),
            "src_video": r.get("src_video", ""),
            "cover": r.get("cover", ""),
            "h3_prompt": result["h3_prompt"],
            "h3_report": result["h3_report"],
        })
    dst.parent.mkdir(parents=True, exist_ok=True)
    dst.write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"OK workflow跑通: {len(out)}/{len(items)} -> {dst}")
    for i, a in enumerate(out, 1):
        print(f"{i}. {a['title']} | src={a['src_video']} | len={len(a['h3_prompt'])}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--package", required=True, help="输入方案包路径")
    ap.add_argument("--out", required=True, help="输出H3提示词路径")
    ap.add_argument("--aspect", default="3:4")
    ap.add_argument("--duration", type=int, default=8)
    args = ap.parse_args()
    asyncio.run(run_package(Path(args.package), Path(args.out), args.aspect, args.duration))


if __name__ == "__main__":
    main()
