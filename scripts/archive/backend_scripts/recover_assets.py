"""
从 SQLite 空闲页中恢复 asset_metadata_records。
策略：扫描所有页面，解析 SQLite 记录格式，匹配 asset_metadata_records 表结构。
"""
import struct
import os
import re
import json

DB_PATH = os.path.join(os.path.dirname(__file__), '..', 'instance', 'lport_desktop.db')
PAGE_SIZE = 4096

def read_varint(data: bytes, offset: int) -> tuple[int, int]:
    result = 0
    consumed = 0
    for i in range(min(9, len(data) - offset)):
        b = data[offset + i]
        result = (result << 7) | (b & 0x7F)
        consumed += 1
        if not (b & 0x80):
            return result, consumed
    return result, min(9, len(data) - offset)

def extract_json_objects(text: str) -> list[str]:
    """从文本中提取 JSON 对象"""
    results = []
    depth = 0
    start = -1
    for i, ch in enumerate(text):
        if ch == '{':
            if depth == 0:
                start = i
            depth += 1
        elif ch == '}':
            depth -= 1
            if depth == 0 and start >= 0:
                results.append(text[start:i+1])
    return results

def extract_strings(data: bytes, min_len=6) -> list[str]:
    strings = []
    current = []
    for b in data:
        if 32 <= b < 127:
            current.append(chr(b))
        else:
            if len(current) >= min_len:
                strings.append(''.join(current))
            current = []
    if len(current) >= min_len:
        strings.append(''.join(current))
    return strings

def main():
    file_size = os.path.getsize(DB_PATH)
    total_pages = file_size // PAGE_SIZE

    # asset_metadata_records  schema columns:
    # id, asset_type, filename, file_path, metadata_json, schema_version,
    # architecture_family, semantic_role, user_rating, is_enabled,
    # created_at, updated_at, last_used_at, usage_count
    # 14 columns, serial types vary

    asset_records = []
    seen_filenames = set()

    with open(DB_PATH, 'rb') as f:
        for pg in range(2, total_pages + 1):
            f.seek((pg - 1) * PAGE_SIZE)
            page = f.read(PAGE_SIZE)
            if len(page) < PAGE_SIZE:
                continue

            strings = extract_strings(page)
            text = ' '.join(strings)

            # Skip pages that look like schema definitions
            if 'CREATE TABLE' in text and 'asset_metadata_records' in text:
                continue

            # Look for asset metadata patterns - must contain a model filename
            has_safetensors = bool(re.search(r'\.(safetensors|ckpt|pt|pth)\b', text))
            has_arch_family = bool(re.search(r'architecture_family|sdxl|pony|illustrious|flux|sd15|sd3|anima', text, re.IGNORECASE))
            has_semantic = bool(re.search(r'semantic_role|trigger_mode|primary_trigger|concept_tags', text, re.IGNORECASE))

            if not has_safetensors:
                continue
            if not (has_arch_family or has_semantic):
                continue

            # Extract filenames
            filenames = re.findall(r'([\w\-_+\.]+\.(?:safetensors|ckpt|pt|pth))', text)

            # Extract architecture_family
            arch_match = re.search(r'(?:architecture_family["\s:]+)(sdxl|pony|illustrious|sd15|sd3|sd35|flux|anima|noobai|animagine|qwen_image|hidream|hunyuan_image|kolors|pixart|playground|other|sdxl3)', text, re.IGNORECASE)

            # Extract semantic_role
            role_match = re.search(r'(?:semantic_role["\s:]+)(character|style|outfit|pose|concept|detail|quality|effect|fix|background|expression|lighting|object|body|hair)', text, re.IGNORECASE)

            # Extract trigger info
            trigger_match = re.search(r'(?:primary_trigger["\s:]+)(\w+)', text)
            trigger_mode_match = re.search(r'(?:trigger_mode["\s:]+)(explicit|none|concept_only)', text, re.IGNORECASE)

            # Extract display_name if present
            display_match = re.search(r'(?:display_name["\s:]+)([^"]{1,50})', text)

            # Extract file_path
            path_match = re.search(r'(?:file_path["\s:]+)((?:checkpoints|loras|vae|controlnet|upscale_models|embeddings)/[^"]+)', text)

            arch = arch_match.group(1).lower() if arch_match else None
            role = role_match.group(1).lower() if role_match else None

            for fn in filenames:
                fn_lower = fn.lower()
                if fn_lower in seen_filenames:
                    continue
                # Skip false positives
                if len(fn) < 10 or fn.startswith('vision') or fn.startswith('gen_'):
                    continue

                seen_filenames.add(fn_lower)

                asset_type = 'lora'
                if 'checkpoint' in text.lower() and fn_lower in text.lower():
                    # Try to determine type from context
                    pass

                record = {
                    'page': pg,
                    'filename': fn,
                    'asset_type': 'checkpoint' if any(fn_lower.startswith(p) for p in ['animagine', 'noobai', 'wai', 'hassaku', 'sd_', 'sd1', 'sd2', 'sd3', 'anima', 'flux', 'qwen', 'hunyuan', 'playground', 'illustrious', 'pony']) or fn_lower.endswith('.ckpt') else 'lora',
                    'architecture_family': arch,
                    'semantic_role': role,
                    'primary_trigger': trigger_match.group(1) if trigger_match else None,
                    'trigger_mode': trigger_mode_match.group(1) if trigger_mode_match else None,
                    'display_name': display_match.group(1).strip() if display_match else None,
                    'file_path': path_match.group(1) if path_match else None,
                }
                asset_records.append(record)

    print(f"找到 {len(asset_records)} 条可恢复的资产元数据记录\n")

    # Group by asset type
    checkpoints = [r for r in asset_records if r['asset_type'] == 'checkpoint']
    loras = [r for r in asset_records if r['asset_type'] == 'lora']

    print(f"=== Checkpoints ({len(checkpoints)}) ===")
    for r in checkpoints:
        print(f"  {r['filename']}")
        print(f"    arch={r['architecture_family']} path={r['file_path']}")
        print()

    print(f"=== LoRAs ({len(loras)}) ===")
    for r in loras:
        print(f"  {r['filename']}")
        print(f"    arch={r['architecture_family']} role={r['semantic_role']} trigger={r['primary_trigger']} mode={r['trigger_mode']}")
        print()

    # Export as JSON for restoration
    out_path = os.path.join(os.path.dirname(__file__), '..', 'instance', 'recovered_assets.json')
    with open(out_path, 'w', encoding='utf-8') as out:
        json.dump(asset_records, out, ensure_ascii=False, indent=2)
    print(f"导出到: {out_path}")

    # Generate SQL to restore
    sql_path = os.path.join(os.path.dirname(__file__), '..', 'instance', 'recovered_assets.sql')
    with open(sql_path, 'w', encoding='utf-8') as out:
        out.write('-- 从 SQLite 空闲页恢复的 asset_metadata_records\n')
        out.write('-- 部分字段可能为空，需手动编辑补充\n\n')
        for r in asset_records:
            arch = r['architecture_family'] or ''
            role = r['semantic_role'] or ''
            fp = r['file_path'] or ''
            dn = r['display_name'] or ''
            pt = r['primary_trigger'] or ''
            tm = r['trigger_mode'] or 'none'
            now = '2026-06-09 23:00:00'
            metadata = json.dumps({
                'schema_version': 'v1.1',
                'asset_type': r['asset_type'],
                'filename': r['filename'],
                'file_path': fp,
                'display_name': dn,
                'architecture_family': arch,
                'compatible_with': [],
                'user_notes': '',
                'is_enabled': True,
                'usage_count': 0,
                'last_used_at': None,
                'semantic_role': role,
                'trigger_mode': tm,
                'primary_trigger': pt,
                'alternative_triggers': [],
                'concept_tags': [],
                'trigger_placement': 'both',
                'strength_default': None,
                'strength_range_max': None,
            }, ensure_ascii=False)
            out.write(f"INSERT INTO asset_metadata_records (asset_type, filename, file_path, metadata_json, schema_version, architecture_family, semantic_role, is_enabled, created_at, updated_at, usage_count)\n")
            out.write(f"VALUES ('{r['asset_type']}', '{r['filename']}', '{fp}', '{metadata}', 'v1.1', '{arch}', '{role}', 1, '{now}', '{now}', 0);\n\n")
    print(f"SQL 导出到: {sql_path}")

if __name__ == '__main__':
    main()
