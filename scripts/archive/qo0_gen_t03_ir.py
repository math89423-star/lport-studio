"""
Generate T03 IR via LLM-0I for the quality offensive audit pack.
T03 raw intent: "初音未来" (Hatsune Miku)
"""
import asyncio, json, os, sys, time

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "..", "..", "..", "app", "plugins", "functional", "visual_blueprint_system"))
import httpx

LLM_URL = "http://192.168.0.103:8080/v1/chat/completions"
OUT_DIR = "docs/anima_quality_offensive/ANIMA_QO_AUDIT_20260602_1859/01_inputs/T03"

async def main():
    # Load intent_core skill
    skill_path = "app/plugins/functional/visual_blueprint_system/intent_blueprint/skills/intent_core.zh.md"
    with open(skill_path, encoding="utf-8") as f:
        sp = f.read()

    raw = "初音未来"
    up = f"## 用户创作意图\n\n{raw}\n\n请将以上意图转换为 VisualBlueprintIR JSON。task_mode=general, language=zh"

    print(f"Calling LLM-0I for T03 IR generation...")
    t0 = time.time()
    async with httpx.AsyncClient(timeout=180) as c:
        r = await c.post(LLM_URL, json={
            "model": "model-instruct.gguf",
            "messages": [{"role": "system", "content": sp}, {"role": "user", "content": up}],
            "temperature": 0.3, "max_tokens": 4096,
        })
        content = r.json()["choices"][0]["message"]["content"]

    # Clean markdown fences
    cleaned = content.strip()
    if cleaned.startswith("```"):
        lines = cleaned.split("\n")
        if lines[0].startswith("```"): lines = lines[1:]
        if lines and lines[-1].startswith("```"): lines = lines[:-1]
        cleaned = "\n".join(lines)

    ir = json.loads(cleaned)
    elapsed = time.time() - t0
    print(f"  Generated IR with {len(ir.get('key_concepts',[]))} concepts in {elapsed:.0f}s")

    out_path = os.path.join(OUT_DIR, "visual_blueprint_ir.json")
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(ir, f, ensure_ascii=False, indent=2)
    print(f"  Saved: {out_path}")

if __name__ == "__main__":
    asyncio.run(main())
