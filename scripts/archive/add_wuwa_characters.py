"""
Add missing Wuthering Waves (鸣潮) characters to sdxl_entity_quarantine.json.

One-shot script — run once to backfill the roster. Uses the Danbooru tag
convention: `character_name_(wuthering_waves)`. Preserves CRLF line endings.

Sources:
  - zh.wikipedia.org/zh/鳴潮角色列表 (full roster)
  - safebooru.donmai.us/forum_topics/27205 (Danbooru tag convention)

Usage:
    python scripts/add_wuwa_characters.py
"""
import json
import os
import sys

sys.stdout.reconfigure(encoding='utf-8')

# ── Paths ───────────────────────────────────────────────────────
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
QUARANTINE = os.path.join(
    ROOT, 'third', 'sdxl_assets', 'glossary', 'data', 'sdxl_entity_quarantine.json'
)

# ── Full 鸣潮 character roster ─────────────────────────────────
# Chinese name → Danbooru English tag. Covers all playable characters as of v2.4.
WUWA_CHARACTERS: dict[str, str] = {
    # ── 瑝珑 (Huanglong) ──
    "漂泊者": "rover_(wuthering_waves)",
    "男性漂泊者": "male_rover_(wuthering_waves)",
    "女性漂泊者": "female_rover_(wuthering_waves)",
    "秧秧": "yangyang_(wuthering_waves)",
    "炽霞": "chixia_(wuthering_waves)",
    "白芷": "baizhi_(wuthering_waves)",
    "莫特斐": "mortefi_(wuthering_waves)",
    "丹瑾": "danjin_(wuthering_waves)",
    "吟霖": "yinlin_(wuthering_waves)",
    "凌阳": "lingyang_(wuthering_waves)",
    "折枝": "zhezhi_(wuthering_waves)",
    "釉瑚": "youhu_(wuthering_waves)",
    "维里奈": "verina_(wuthering_waves)",
    "鉴心": "jianxin_(wuthering_waves)",
    "散华": "sanhua_(wuthering_waves)",
    "忌炎": "jiyan_(wuthering_waves)",
    "今汐": "jinhsi_(wuthering_waves)",
    "长离": "changli_(wuthering_waves)",
    "桃祈": "taoqi_(wuthering_waves)",
    "渊武": "yuanwu_(wuthering_waves)",
    "相里要": "xiangli_yao_(wuthering_waves)",
    "哥舒临": "geshu_lin_(wuthering_waves)",
    "灯灯": "lumi_(wuthering_waves)",
    "仇远": "qiuyuan_(wuthering_waves)",
    # ── 黑海岸 (Black Shores) ──
    "守岸人": "shorekeeper_(wuthering_waves)",
    "椿": "camellya_(wuthering_waves)",
    "安可": "encore_(wuthering_waves)",
    "秋水": "aalto_(wuthering_waves)",
    "卜灵": "buling_(wuthering_waves)",
    "嘉贝莉娜": "galbrena_(wuthering_waves)",
    "千咲": "chisa_(wuthering_waves)",
    # ── 黎那汐塔 (Rinascita) ──
    "珂莱塔": "carlotta_(wuthering_waves)",
    "洛可可": "roccia_(wuthering_waves)",
    "菲比": "phoebe_(wuthering_waves)",
    "布兰特": "brant_(wuthering_waves)",
    "赞妮": "zani_(wuthering_waves)",
    "夏空": "ciaccona_(wuthering_waves)",
    "坎特蕾拉": "cantarella_(wuthering_waves)",
    "卡提希娅": "cartethyia_(wuthering_waves)",
    "露帕": "lupa_(wuthering_waves)",
    "尤诺": "iuno_(wuthering_waves)",
    "奥古斯塔": "augusta_(wuthering_waves)",
    # ── 拉海洛 (La Halo) ──
    "洛瑟菈": "lucilla_(wuthering_waves)",
    "莫宁": "mornye_(wuthering_waves)",
    "琳奈": "lynae_(wuthering_waves)",
    "爱弥斯": "aemeath_(wuthering_waves)",
    "陆·赫斯": "luuk_herssen_(wuthering_waves)",
    "西格莉卡": "sigrika_(wuthering_waves)",
    "绯雪": "hiyuki_(wuthering_waves)",
    "达妮娅": "denia_(wuthering_waves)",
    # ── 残星会 (Fractsidus) ──
    "弗洛洛": "phrolova_(wuthering_waves)",
    "伤痕": "scar_(wuthering_waves)",
    "克里斯托弗": "cristoforo_(wuthering_waves)",
    # ── 新联邦 (New Federation) ──
    "卡卡罗": "calcharo_(wuthering_waves)",
}


def _make_entry(zh_name: str, en_tag: str) -> dict:
    """Build a quarantine entry for a WuWa character."""
    zh_gloss = f"{zh_name}（鸣潮）"
    return {
        "en": en_tag,
        "zh_gloss": zh_gloss,
        "zh_aliases": [zh_name, zh_gloss],
        "synonyms": [],
        "category": "character",
        "subcategory": "identity",
        "tier": "core",
        "rating": "sfw",
        "danbooru_safe": True,
        "rank": 0,
        "source": "curated",
        "is_character_ip": True,
        "entity_type": "character",
        "prompt_policy": "exact_only",
        "semantic_recall": False,
        "renderer_auto_use": False,
        "status": "quarantined",
        "_quarantine_reason": "鸣潮角色桥接补全 (v2.4 全角色)",
    }


def main():
    print(f"Loading: {QUARANTINE}")

    # Detect line endings
    with open(QUARANTINE, 'rb') as f:
        raw = f.read()
    has_crlf = b'\r\n' in raw[:2000]
    line_ending = '\r\n' if has_crlf else '\n'
    print(f"Line endings: {'CRLF' if has_crlf else 'LF'}")

    with open(QUARANTINE, 'r', encoding='utf-8') as f:
        quarantine = json.load(f)

    # Build set of existing en tags for dedup
    existing_tags = {e.get('en', '') for e in quarantine if isinstance(e, dict)}
    existing_zh = {e.get('zh_gloss', '') for e in quarantine if isinstance(e, dict)}

    added = 0
    skipped = 0
    for zh_name, en_tag in WUWA_CHARACTERS.items():
        zh_gloss = f"{zh_name}（鸣潮）"

        if en_tag in existing_tags:
            skipped += 1
            continue
        if zh_gloss in existing_zh:
            skipped += 1
            continue

        entry = _make_entry(zh_name, en_tag)
        quarantine.append(entry)
        existing_tags.add(en_tag)
        existing_zh.add(zh_gloss)
        added += 1
        print(f'  + {zh_name} → {en_tag}')

    print(f'\nAdded: {added}, Skipped (already present): {skipped}')
    print(f'Total quarantine entries: {len(quarantine)}')

    # Write preserving line endings
    json_text = json.dumps(quarantine, ensure_ascii=False, indent=2)
    with open(QUARANTINE, 'wb') as f:
        if has_crlf:
            json_text = json_text.replace('\n', '\r\n')
        f.write(json_text.encode('utf-8'))

    file_size = os.path.getsize(QUARANTINE)
    print(f'Written: {QUARANTINE} ({file_size:,} bytes)')


if __name__ == '__main__':
    main()
