"""
audit_golden_set.py — 用 pipeline wiki 数据逐条审计黄金集翻译分歧

策略:
  1. pipeline wiki 字段是 LLM 基于 Danbooru wiki 生成的中文释义 → 作为语义锚
  2. 比较 golden.zh_gloss vs pipeline.cn_name 第一字段
  3. 以 wiki 释义为裁判依据，判断谁更准确
  4. 自动修明确 case，歧义 case 标 flag 等人审
"""

import json, csv, io, re
from pathlib import Path
from collections import Counter

ROOT = Path(__file__).resolve().parent.parent
GOLDEN_PATH = ROOT / "sdxl_assets" / "glossary_etl" / "data" / "golden_set_1200.jsonl"
REPO_B_DIR = Path("C:/Users/Administrator/Downloads/DanbooruSearchOnline-main/DanbooruSearchOnline-main")
TAGS_CSV = REPO_B_DIR / "origin_database" / "tags_enhanced.csv"
OUT_PATH = ROOT / "sdxl_assets" / "glossary_etl" / "data" / "golden_set_1200.jsonl"
AUDIT_LOG = ROOT / "sdxl_assets" / "glossary_etl" / "data" / "golden_audit_log.md"

def load_pipeline():
    """加载 pipeline tags → {name: {cn_name, wiki, ...}}"""
    tags = {}
    content = None
    for enc in ["utf-8", "gb18030", "gbk", "latin-1"]:
        try:
            with open(TAGS_CSV, "r", encoding=enc) as f:
                content = f.read()
            break
        except (UnicodeDecodeError, UnicodeError):
            continue
    reader = csv.DictReader(io.StringIO(content))
    for row in reader:
        name = (row.get("name") or "").strip()
        if name:
            tags[name] = {
                "cn_name": (row.get("cn_name") or "").strip(),
                "wiki": (row.get("wiki") or "").strip(),
                "post_count": int(row.get("post_count", 0)),
                "category": (row.get("category") or "").strip(),
                "nsfw": (row.get("nsfw") or "0").strip(),
            }
    return tags

def load_golden():
    entries = []
    with open(GOLDEN_PATH, "r", encoding="utf-8") as f:
        for line in f:
            if line.strip():
                entries.append(json.loads(line))
    return entries

# ── Judgment functions ──

def pipe_cn_first(pipe_entry):
    """取 pipeline cn_name 第一字段"""
    cn = pipe_entry.get("cn_name", "")
    parts = [p.strip() for p in cn.replace("，", ",").split(",") if p.strip()]
    return parts[0] if parts else ""

def pipe_cn_all(pipe_entry):
    """取 pipeline cn_name 全部字段"""
    cn = pipe_entry.get("cn_name", "")
    return [p.strip() for p in cn.replace("，", ",").split(",") if p.strip()]

def judge_by_wiki(golden_entry, pipe_entry, ge):
    """
    基于 pipeline wiki 释义判断哪个翻译更好。

    Returns: ("pipe", reason) | ("golden", reason) | ("ambiguous", reason)
    """
    golden_zh = golden_entry.get("zh_gloss", "").strip()
    pipe_first = pipe_cn_first(pipe_entry)
    pipe_all = pipe_cn_all(pipe_entry)
    wiki = pipe_entry.get("wiki", "").strip()

    if not golden_zh:
        return ("pipe", "golden zh_gloss empty")
    if not pipe_first:
        return ("golden", "pipeline cn_name empty")

    # 完全相同 → 不应该是 zh_differs (防御)
    if golden_zh == pipe_first:
        return ("golden", "identical, keep golden")

    # ── Rule engine ──

    # char overlap ratio
    g_chars = set(golden_zh)
    p_chars = set(pipe_first)
    union = g_chars | p_chars
    overlap = len(g_chars & p_chars) / max(len(union), 1)

    # R1: golden 含 "/" 多个释义 → pipe 取其一，取 pipe
    if "/" in golden_zh and "/" not in pipe_first:
        return ("pipe", "golden multiple gloss with '/', pipe singular")

    # R2: 颜色词统一: "X色Y" → "XY"
    color_prefix = re.match(r"^(红|橙|黄|绿|蓝|紫|棕|黑|白|灰|粉|青|金|银|水|肉|桃|米|茶)色(.+)$", golden_zh)
    if color_prefix:
        short_form = color_prefix.group(1) + color_prefix.group(2)
        if pipe_first == short_form:
            return ("pipe", f"color shorthand: '{pipe_first}' standard, golden verbose")

    # R3: golden 末尾有 "的X" 冗余
    de_redundant = re.sub(r"的([^的]+)$", r"\1", golden_zh)
    if de_redundant == pipe_first:
        return ("pipe", f"pipe removes '的': '{pipe_first}'")

    # R4: golden 含 "（" 括号注释 → pipe 不含
    if "（" in golden_zh and "（" not in pipe_first:
        return ("pipe", "golden parenthetical, pipe simpler")

    # R5: pipe 在 wiki 中出现且 golden 不在 → pipe 锚定
    if len(pipe_first) >= 2 and pipe_first in wiki and golden_zh not in wiki:
        return ("pipe", f"pipe '{pipe_first}' in wiki, golden not")

    # R6: golden 在 wiki 中出现且 pipe 不在 → golden 锚定
    if len(golden_zh) >= 2 and golden_zh in wiki and pipe_first not in wiki:
        return ("golden", f"golden in wiki, pipe not")

    # R7: high overlap (>50% chars shared) → near-synonym, keep golden (stability)
    if overlap > 0.5:
        return ("golden", f"near-synonym (overlap={overlap:.0%}), keep golden")

    # R8: pipe is shorter standard abbreviation (≤3 chars) and golden is wordy
    #     e.g. 黑发/橙瞳/巨乳/贫乳/独角/金色/摸头/抓衣服/鼻红/流泪/挂脖式
    if len(pipe_first) <= 3 and len(golden_zh) >= 4:
        # pipe chars are mostly in golden or wiki
        p_in_g = len([c for c in pipe_first if c in golden_zh]) / max(len(pipe_first), 1)
        p_in_w = len([c for c in pipe_first if c in wiki]) / max(len(pipe_first), 1)
        if p_in_g > 0.5 or p_in_w > 0.5:
            return ("pipe", f"pipe concise '{pipe_first}' vs golden verbose '{golden_zh}'")

    # R9: pipe clearly more standard ACG term (wiki-attested + shorter + low overlap)
    if len(pipe_first) < len(golden_zh) and overlap < 0.4:
        p_in_w = pipe_first in wiki
        g_in_w = golden_zh in wiki
        if p_in_w and not g_in_w:
            return ("pipe", f"pipe '{pipe_first}' wiki-attested ACG term, golden not")
        # No wiki attestation for either but pipe is much shorter (<60% of golden length)
        if len(pipe_first) < len(golden_zh) * 0.6:
            return ("pipe", f"pipe '{pipe_first}' more concise ({len(pipe_first)} vs {len(golden_zh)} chars)")

    # R10: golden is clearly more descriptive/accurate and pipe is too terse
    if len(golden_zh) > len(pipe_first) * 2 and overlap < 0.3:
        if golden_zh in wiki:
            return ("golden", f"golden descriptive '{golden_zh}' matches wiki, pipe too terse")

    # R11: pipe is single char or clearly empty/invalid
    if len(pipe_first) <= 1:
        return ("golden", f"pipe invalid: '{pipe_first}'")
    # pipe starts with ! or other non-Chinese symbol → golden wins
    if not re.search(r'[一-鿿]', pipe_first) and re.search(r'[一-鿿]', golden_zh):
        return ("golden", f"pipe non-Chinese '{pipe_first}', golden has Chinese")

    # R12: Extract 2-char+ keywords from wiki, count hits in each translation
    wiki_kw = set(re.findall(r'[一-鿿]{2,3}', wiki))
    g_hits = sum(1 for kw in wiki_kw if kw in golden_zh)
    p_hits = sum(1 for kw in wiki_kw if kw in pipe_first)
    if p_hits > g_hits + 1:
        return ("pipe", f"pipe has {p_hits} wiki keyword hits vs golden {g_hits}")
    if g_hits > p_hits + 2:
        return ("golden", f"golden has {g_hits} wiki keyword hits vs pipe {p_hits}")

    # R13: Golden contains pipe as substring or vice versa → near synonym, keep golden
    if pipe_first in golden_zh or golden_zh in pipe_first:
        return ("golden", f"substring relation, keep golden")

    # R14: Both are 2-char terms with same first char → near synonym
    if len(golden_zh) == 2 and len(pipe_first) == 2 and golden_zh[0] == pipe_first[0]:
        return ("golden", f"2-char near synonym (same prefix), keep golden")

    # Default: ambiguous
    return ("ambiguous", f"overlap={overlap:.0%}: golden='{golden_zh}' pipe='{pipe_first}'")

def judge_nsfw(golden_entry, pipe_entry):
    """综合 pipeline nsfw + wiki 判断安全路由"""
    pipe_nsfw = pipe_entry.get("nsfw", "0")
    golden_route = golden_entry.get("lport_safety_route", "safe")
    golden_allowed = golden_entry.get("renderer_allowed", True)
    wiki = pipe_entry.get("wiki", "")
    en = golden_entry.get("en", "")

    flags = []
    new_route = golden_route
    new_allowed = golden_allowed

    # Pipeline says nsfw=1 but golden says safe → review
    if pipe_nsfw == "1" and golden_route == "safe" and golden_allowed is True:
        # Check if it's a legitimate disagreement
        sensitive_signals = ["裸露", "性", "生殖", "恋物", "BDSM", "束缚", "暴力", "血", "血腥", "成人", "NSFW"]
        wiki_has_signal = any(s in wiki for s in sensitive_signals)
        en_has_signal = any(s in en for s in ["blood", "panties", "bra", "breast", "pubic", "gag", "bondage", "nsfw"])

        if wiki_has_signal or en_has_signal:
            new_route = "sensitive"
            if any(s in wiki for s in ["性行为", "性交", "裸露生殖", "成人内容"]):
                new_route = "adult"
                new_allowed = False
            flags.append(f"nsfw_upgraded: {golden_route}→{new_route} (pipeline nsfw=1, wiki evidence)")

    # Pipeline says nsfw=0 but golden is restricted → potentially over-restrictive
    if pipe_nsfw == "0" and golden_route in ("adult", "sensitive") and golden_allowed is False:
        flags.append("golden_over_restricted: pipeline says safe, review needed")

    return new_route, new_allowed, flags

def main():
    golden = load_golden()
    pipe_tags = load_pipeline()
    print(f"Golden: {len(golden)}, Pipeline: {len(pipe_tags)}")

    stats = Counter()
    audit_items = []
    updated = 0

    for ge in golden:
        en = ge["en"]
        pipe = pipe_tags.get(en)
        if not pipe:
            continue

        # ── ZH judgment ──
        zh_result = judge_by_wiki(ge, pipe, ge)
        stats[zh_result[0]] += 1

        item = {
            "en": en,
            "golden_label": ge["golden_label"],
            "old_zh_gloss": ge["zh_gloss"],
            "pipe_cn_first": pipe_cn_first(pipe),
            "pipe_wiki": pipe.get("wiki", "")[:200],
            "judgment": zh_result[0],
            "reason": zh_result[1],
        }

        if zh_result[0] == "pipe":
            # Update golden set with pipeline's translation
            pipe_parts = pipe_cn_all(pipe)
            ge["zh_gloss"] = pipe_parts[0] if pipe_parts else ge["zh_gloss"]
            # Also incorporate pipeline aliases if better
            if len(pipe_parts) > 1:
                existing_aliases = set(ge.get("zh_aliases", []))
                for p in pipe_parts[1:5]:
                    if p not in existing_aliases and len(p) > 1:
                        existing_aliases.add(p)
                ge["zh_aliases"] = list(existing_aliases)[:5]
            updated += 1
            item["new_zh_gloss"] = ge["zh_gloss"]

        # ── NSFW judgment ──
        new_route, new_allowed, nsfw_flags = judge_nsfw(ge, pipe)
        if nsfw_flags:
            ge["lport_safety_route"] = new_route
            ge["renderer_allowed"] = new_allowed
            item["nsfw_flags"] = nsfw_flags
            item["new_safety_route"] = new_route
            item["new_renderer_allowed"] = new_allowed
            stats["nsfw_updated"] += 1

        # ── Mark verification ──
        if zh_result[0] in ("golden", "pipe"):
            ge["verified_by"] = "cross_validated"
            ge["verified_at"] = "2026-06-04"
            stats["verified"] += 1

        if zh_result[0] == "ambiguous":
            item["needs_human"] = True
            stats["needs_human"] += 1

        audit_items.append(item)

    # ── Write updated golden set ──
    with open(OUT_PATH, "w", encoding="utf-8") as f:
        for item in golden:
            f.write(json.dumps(item, ensure_ascii=False) + "\n")

    # ── Write audit log ──
    lines = []
    lines.append("# Golden Set Audit Log")
    lines.append(f"")
    lines.append
    lines.append(f"**Golden entries**: {len(golden)}")
    lines.append(f"**Pipeline coverage**: {sum(1 for ge in golden if ge['en'] in pipe_tags)}/{len(golden)}")
    lines.append(f"")
    lines.append(f"## Summary")
    lines.append(f"| Judgment | Count |")
    lines.append(f"|---|---|")
    for k in ["pipe", "golden", "ambiguous"]:
        lines.append(f"| {k} | {stats.get(k,0)} |")
    lines.append(f"| verified | {stats.get('verified',0)} |")
    lines.append(f"| needs_human | {stats.get('needs_human',0)} |")
    lines.append(f"| nsfw_updated | {stats.get('nsfw_updated',0)} |")
    lines.append(f"| zh_gloss updated | {updated} |")
    lines.append(f"")

    # Pipe-wins examples
    pipe_wins = [a for a in audit_items if a["judgment"] == "pipe"]
    lines.append(f"## Pipeline Wins (Auto-Updated) — {len(pipe_wins)} entries")
    lines.append(f"| en | old golden | pipe | reason |")
    lines.append(f"|---|---|---|---|")
    for a in pipe_wins[:80]:
        lines.append(f"| {a['en']} | {a['old_zh_gloss']} | {a.get('new_zh_gloss','')} | {a['reason'][:100]} |")

    # Golden-wins examples
    golden_wins = [a for a in audit_items if a["judgment"] == "golden"]
    lines.append(f"")
    lines.append(f"## Golden Wins (Kept) — {len(golden_wins)} entries")
    lines.append(f"| en | golden | pipe | reason |")
    lines.append(f"|---|---|---|---|")
    for a in golden_wins[:30]:
        lines.append(f"| {a['en']} | {a['old_zh_gloss']} | {a['pipe_cn_first']} | {a['reason'][:100]} |")

    # Ambiguous
    ambiguous = [a for a in audit_items if a["judgment"] == "ambiguous"]
    lines.append(f"")
    lines.append(f"## Ambiguous (Needs Human) — {len(ambiguous)} entries")
    lines.append(f"| en | golden | pipe | wiki excerpt |")
    lines.append(f"|---|---|---|---|")
    for a in ambiguous:
        lines.append(f"| {a['en']} | {a['old_zh_gloss']} | {a['pipe_cn_first']} | {a['pipe_wiki'][:80]} |")

    # NSFW updates
    nsfw_items = [a for a in audit_items if "nsfw_flags" in a]
    lines.append(f"")
    lines.append(f"## NSFW/Safety Updates — {len(nsfw_items)} entries")
    lines.append(f"| en | new route | new allowed | flags |")
    lines.append(f"|---|---|---|---|")
    for a in nsfw_items:
        lines.append(f"| {a['en']} | {a.get('new_safety_route','')} | {a.get('new_renderer_allowed','')} | {', '.join(a.get('nsfw_flags',[]))} |")

    with open(AUDIT_LOG, "w", encoding="utf-8") as f:
        f.write("\n".join(lines))

    print(f"\n{'='*60}")
    print(f"Audit Complete")
    print(f"{'='*60}")
    print(f"pipe wins (updated): {stats.get('pipe',0)}")
    print(f"golden wins (kept):  {stats.get('golden',0)}")
    print(f"ambiguous (human):   {stats.get('ambiguous',0)}")
    print(f"nsfw updated:        {stats.get('nsfw_updated',0)}")
    print(f"total verified:      {stats.get('verified',0)}")
    print(f"needs human:         {stats.get('needs_human',0)}")
    print(f"\nGolden set: {OUT_PATH}")
    print(f"Audit log:  {AUDIT_LOG}")

if __name__ == "__main__":
    main()
