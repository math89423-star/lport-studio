"""
QO-0: Call GPT-image-2 (VectorEngine) for baseline images.
Uses same raw Chinese intent as Anima pipeline will use.
Generates 2 images per sample at 1024x1024.
"""
import os, sys, json, time, base64

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "app", "backend"))
import httpx

API_KEY = os.environ.get("LPORT_TEST_API_KEY", "")
BASE_URL = "https://api.vectorengine.ai"
MODEL = "gpt-image-2"

SAMPLES = {
    "T03": u"初音未来",
    "FULL_E01": u"夜晚樱花树下的和服少女，周围漂浮着发光的萤火虫，远处有神社鸟居",
    "FULL_E02": u"赛博朋克屋顶上的独行侠客，霓虹灯逆光剪影，俯瞰未来城市，下雨",
}

OUT_BASE = "docs/anima_quality_offensive/ANIMA_QO_AUDIT_20260602_1859/02_gpt_baseline"


def call_gpt_image(prompt_text, n=2, size="1024x1024", quality="medium"):
    """Call GPT-image-2 API via VectorEngine."""
    client = httpx.Client(timeout=120, trust_env=False)
    try:
        r = client.post(
            f"{BASE_URL}/v1/images/generations",
            headers={
                "Accept": "application/json",
                "Authorization": f"Bearer {API_KEY}",
                "Content-Type": "application/json",
            },
            json={
                "model": MODEL,
                "prompt": prompt_text,
                "n": n,
                "size": size,
                "quality": quality,
                "format": "b64_json",
            },
        )
        if r.status_code != 200:
            print(f"  ERROR HTTP {r.status_code}: {r.text[:500]}")
            return None

        data = r.json()
        images = data.get("data", [])
        if not images:
            print(f"  ERROR: no images in response")
            return None

        result_bytes = []
        for i, item in enumerate(images):
            if "b64_json" in item:
                img_bytes = base64.b64decode(item["b64_json"])
            elif "url" in item:
                img_r = client.get(item["url"], timeout=60)
                img_bytes = img_r.content
            else:
                print(f"  ERROR: image {i} has no b64_json or url")
                continue
            result_bytes.append(img_bytes)

        return result_bytes
    finally:
        client.close()


def main():
    print("=" * 60)
    print("QO-0: GPT-image-2 Baseline Generation")
    print(f"Model: {MODEL} @ {BASE_URL}")
    print(f"Samples: {len(SAMPLES)} (2 images each)")
    print("=" * 60)

    for case_id, intent_text in SAMPLES.items():
        print(f"\n[{case_id}] Intent: {intent_text[:80]}...")
        out_dir = os.path.join(OUT_BASE, case_id)
        os.makedirs(out_dir, exist_ok=True)

        t0 = time.time()
        images = call_gpt_image(intent_text, n=2)
        elapsed = time.time() - t0

        if images is None:
            print(f"  FAILED after {elapsed:.0f}s")
            continue

        print(f"  Got {len(images)} images in {elapsed:.0f}s")
        for i, img_bytes in enumerate(images):
            out_path = os.path.join(out_dir, f"gpt_image_2_output_{i+1:02d}.png")
            with open(out_path, "wb") as f:
                f.write(img_bytes)
            print(f"  Saved: {out_path} ({len(img_bytes)} bytes)")

        # Save prompt metadata
        meta = {
            "case_id": case_id,
            "prompt_text": intent_text,
            "model": MODEL,
            "api_endpoint": f"{BASE_URL}/v1/images/generations",
            "size": "1024x1024",
            "quality": "medium",
            "n": 2,
            "generated_at": "2026-06-02T18:59:00",
            "image_count": len(images) if images else 0,
        }
        with open(os.path.join(out_dir, "generation_meta.json"), "w", encoding="utf-8") as f:
            json.dump(meta, f, ensure_ascii=False, indent=2)

        # Write pm_notes placeholder
        pm_notes_path = os.path.join(out_dir, "pm_notes_on_gpt.md")
        if not os.path.exists(pm_notes_path):
            with open(pm_notes_path, "w", encoding="utf-8") as f:
                f.write(f"# PM Notes on GPT-image-2 Baseline — {case_id}\n\n")
                f.write("> PM review pending\n\n")
                f.write("## Observations\n\n- [ ] Structure integrity:\n- [ ] Core intent fidelity:\n- [ ] Shot quality:\n- [ ] Mood/atmosphere:\n- [ ] Anime aesthetic:\n- [ ] Wow score (0-10):\n\n")
                f.write("## Best image selected as reference\n\n- Image: (select one)\n- Reason:\n")

    print(f"\nDone. Output: {OUT_BASE}/")


if __name__ == "__main__":
    main()
