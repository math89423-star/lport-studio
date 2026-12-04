"""
SQLite 空闲页数据恢复脚本 v2
正确解析 freelist trunk page 结构，扫描所有可恢复数据。
"""
import struct
import os
import re

DB_PATH = os.path.join(os.path.dirname(__file__), '..', 'instance', 'lport_desktop.db')
PAGE_SIZE = 4096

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
    print(f"DB: {file_size/1024/1024:.1f} MB, {total_pages} pages")

    with open(DB_PATH, 'rb') as f:
        # Read page 1 header
        header = f.read(100)
        freelist_start = struct.unpack('>I', header[32:36])[0]
        total_freelist = struct.unpack('>I', header[36:40])[0]
        print(f"Freelist trunk start: page {freelist_start}, total free: {total_freelist} pages")

        # Collect ALL freelist leaf pages by walking trunk structure
        freelist_leaves = []
        next_trunk = freelist_start
        trunk_count = 0
        while next_trunk != 0 and trunk_count < 1000:
            f.seek((next_trunk - 1) * PAGE_SIZE)
            trunk_page = f.read(PAGE_SIZE)
            next_trunk = struct.unpack('>I', trunk_page[0:4])[0]
            num_leaves = struct.unpack('>I', trunk_page[4:8])[0]
            for i in range(num_leaves):
                offset = 8 + i * 4
                if offset + 4 <= PAGE_SIZE:
                    leaf = struct.unpack('>I', trunk_page[offset:offset+4])[0]
                    if leaf > 0 and leaf < total_pages:
                        freelist_leaves.append(leaf)
            trunk_count += 1

        print(f"Trunk pages walked: {trunk_count}, leaf pages collected: {len(freelist_leaves)}")

        # Also scan ALL pages except page 1 (which is active schema)
        # Collect all pages that are NOT in the active tree roots
        # For simplicity: scan all pages from 2 to total_pages
        gpu_candidates = []
        asset_candidates = []
        llm_candidates = []
        all_with_text = []

        for pg_num in range(2, total_pages + 1):
            f.seek((pg_num - 1) * PAGE_SIZE)
            page = f.read(PAGE_SIZE)
            if len(page) < 4:
                continue

            strings = extract_strings(page, min_len=5)
            if not strings:
                continue

            text = ' '.join(strings)

            # GPU config patterns
            if re.search(r'https?://\d+\.\d+\.\d+\.\d+:\d+|comfyui|models_path|custom_nodes_path|daemon_port|engine_type|cached_assets|asset_search_paths', text, re.IGNORECASE):
                gpu_candidates.append((pg_num, strings))

            # Asset metadata patterns
            if re.search(r'\.(safetensors|ckpt|pt|pth|bin)\b|architecture_family|semantic_role|trigger_mode|metadata_json|asset_metadata', text, re.IGNORECASE):
                asset_candidates.append((pg_num, strings))

            # LLM config
            if re.search(r'sk-|api[_-]?key|openai|anthropic|claude|deepseek|llm_config|token_budget|model_name', text, re.IGNORECASE):
                llm_candidates.append((pg_num, strings))

            if len(strings) > 2:
                all_with_text.append(pg_num)

        print(f"\n含文本页总数: {len(all_with_text)}")
        print(f"GPU config 候选: {len(gpu_candidates)} 页")
        print(f"Asset metadata 候选: {len(asset_candidates)} 页")
        print(f"LLM config 候选: {len(llm_candidates)} 页")

        # Print ALL GPU candidates in full detail
        print(f"\n{'='*60}")
        print(f"GPU CONFIG 候选数据")
        print(f"{'='*60}")
        for pg_num, strings in gpu_candidates:
            print(f"\n--- Page {pg_num} ---")
            for s in strings:
                print(f"  [{len(s)}] {s}")

        # LLM config
        print(f"\n{'='*60}")
        print(f"LLM CONFIG 候选数据")
        print(f"{'='*60}")
        for pg_num, strings in llm_candidates:
            print(f"\n--- Page {pg_num} ---")
            for s in strings:
                print(f"  [{len(s)}] {s}")

        # Asset metadata (first 30 pages)
        print(f"\n{'='*60}")
        print(f"ASSET METADATA 候选数据")
        print(f"{'='*60}")
        for pg_num, strings in asset_candidates[:30]:
            print(f"\n--- Page {pg_num} ---")
            for s in strings[:20]:
                print(f"  [{len(s)}] {s}")

        # Summary
        print(f"\n{'='*60}")
        print(f"恢复摘要")
        print(f"{'='*60}")
        if gpu_candidates:
            print("找到 GPU 配置相关数据! 请查看上方的 URL 和配置信息。")
        else:
            print("未找到 GPU 配置数据 — 空闲页中无残留或已被覆盖。")
        if llm_candidates:
            print("找到 LLM 配置相关数据!")
        if asset_candidates:
            print(f"找到 {len(asset_candidates)} 页资产元数据残留。")

if __name__ == '__main__':
    main()
