"""第一截 workflow：AD-02 10套皮 → h3_prompt 节点批量 → H3 8s竖屏3:4。

跑法：PYTHONPATH=app/plugins python app/plugins/functional/h3_prompt/workflow_run_ad02.py
输入：app/backend/data/outputs/batch10s_1013/AD-02-reskin10.json（10条套皮）
输出：app/backend/data/outputs/batch10s_1013/AD-02-H3-8s-node.json（节点跑出来的10条H3）
全程走节点 execute()，不是手写提示词。
"""
import asyncio
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(ROOT / "app" / "plugins"))

from functional.h3_prompt.plugin import H3PromptPlugin

SRC = ROOT / "app/backend/data/outputs/batch10s_1013/AD-02-reskin10.json"
DST = ROOT / "app/backend/data/outputs/batch10s_1013/AD-02-H3-8s-node.json"


async def main() -> None:
    reskins = json.loads(SRC.read_text(encoding="utf-8"))
    assert len(reskins) == 10, f"输入须10条，实际{len(reskins)}"
    plugin = H3PromptPlugin()
    out = []
    for r in reskins:
        result = await plugin.execute({
            "title": r["title"],
            "look_en": r["image_prompt_en"],
            "hook_cn": f"{r['hook_cn']}！",
            "cta_cn": f"{r['cta_cn']}！",
            "aspect": "3:4",
            "duration_s": 8,
        }, {})
        out.append({"title": r["title"], "hook_cn": r["hook_cn"],
                    "cta_cn": r["cta_cn"], "h3_prompt": result["h3_prompt"],
                    "h3_report": result["h3_report"]})
    DST.write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"OK workflow跑通：{len(out)}/10 -> {DST}")


if __name__ == "__main__":
    asyncio.run(main())
