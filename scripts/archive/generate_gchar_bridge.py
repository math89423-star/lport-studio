"""
Generate gchar_zh_en_bridge.json from gchar game character registries.

Enumerates all characters from the 10 gchar-supported games, extracts
Chinese name → English name mappings, and writes a compact bridge JSON
that supplements the quarantine-based zh_en bridge for offline fallback.

Usage:
    python scripts/generate_gchar_bridge.py

Output:
    third/sdxl_assets/glossary/data/gchar_zh_en_bridge.json
"""
import json
import sys
import importlib
import socket

sys.stdout.reconfigure(encoding='utf-8')

# ── Paths ───────────────────────────────────────────────────────
OUTPUT = (
    r'D:\L-Port-Comfy\third\sdxl_assets\glossary\data'
    if sys.platform == 'win32' else
    '/mnt/d/L-Port-Comfy/third/sdxl_assets/glossary/data'
) + '/gchar_zh_en_bridge.json'

# ── Timeout guard ───────────────────────────────────────────────
_GCHAR_TIMEOUT = 30  # seconds for all games combined

# ── Game priority for collision resolution ──────────────────────
# Higher priority = processed first, wins on name collision.
# Character-RPG games first (high deepghs coverage), military/ship games last.
_GAME_PRIORITY = [
    'starrail',
    'genshin',
    'fgo',
    'arknights',
    'bluearchive',
    'nikke',
    'pathtonowhere',
    'neuralcloud',
    'azurlane',
    'girlsfrontline',
]


def _register_name(bridge: dict[str, str], zh_name: str, enname: str,
                   collisions: dict[str, list[tuple[str, str]]],
                   game_name: str) -> int:
    """Register a zh→en mapping, tracking collisions. Returns 1 if added, 0 if skipped."""
    added = 0
    zh = zh_name.strip()
    if not zh:
        return 0
    if zh not in bridge:
        bridge[zh] = enname
        added += 1
    elif bridge[zh] != enname:
        # Record cross-game collision (not same-game duplicate)
        if zh not in collisions:
            collisions[zh] = []
        collisions[zh].append((game_name, enname))
    # Bare name variant
    bare = zh.split('（')[0].split('(')[0].strip()
    if bare and bare != zh and bare not in bridge:
        bridge[bare] = enname
        added += 1
    return added


def collect_all_pairs():
    """Enumerate all characters from gchar games, return dict[zh_name, en_name].

    Games are processed in priority order so that character-RPG games
    (starrail, genshin) win collisions over military/ship games (azurlane).
    """
    from gchar.games.base.character import list_all_characters

    bridge: dict[str, str] = {}
    collisions: dict[str, list[tuple[str, str]]] = {}
    stats: dict[str, int] = {}

    for game_name in _GAME_PRIORITY:
        try:
            mod = importlib.import_module(f'gchar.games.{game_name}')
            cls = getattr(mod, 'Character')
            chars = list_all_characters(cls)
            count = 0
            for c in chars:
                enname = str(getattr(c, 'enname', '') or '').strip()
                if not enname:
                    continue
                # Primary Chinese name
                cnname = str(getattr(c, 'cnname', '') or '').strip()
                count += _register_name(bridge, cnname, enname, collisions, game_name)
                # Alternate Chinese names
                for cn in (getattr(c, 'cnnames', []) or []):
                    count += _register_name(bridge, str(cn), enname, collisions, game_name)
            stats[game_name] = count
        except Exception as e:
            stats[game_name] = -1
            print(f'  [WARN] {game_name}: {e}', file=sys.stderr)

    return bridge, stats, collisions


def main():
    print('Generating gchar zh-en bridge...')

    old_timeout = socket.getdefaulttimeout()
    socket.setdefaulttimeout(_GCHAR_TIMEOUT)
    try:
        bridge, stats, collisions = collect_all_pairs()
    finally:
        socket.setdefaulttimeout(old_timeout)

    # ── Report ──
    print(f'\nGame stats:')
    for game in _GAME_PRIORITY:
        count = stats.get(game, 'SKIPPED')
        status = f'{count} pairs' if isinstance(count, int) and count >= 0 else str(count)
        print(f'  {game}: {status}')
    print(f'\nTotal unique mappings: {len(bridge)}')

    if collisions:
        print(f'\nCross-game collisions ({len(collisions)} names):')
        for zh, entries in sorted(collisions.items()):
            games = ', '.join(f'{g}:{e}' for g, e in entries)
            print(f'  {zh} → kept: {bridge[zh]}, rejected: [{games}]')

    # ── Write ──
    with open(OUTPUT, 'w', encoding='utf-8') as f:
        json.dump(bridge, f, ensure_ascii=False, indent=2)

    file_size = __import__('os').path.getsize(OUTPUT)
    print(f'Written: {OUTPUT} ({file_size:,} bytes)')


if __name__ == '__main__':
    main()
