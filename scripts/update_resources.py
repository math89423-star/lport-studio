"""
Update external resources and regenerate derived data.

Covers:
  1. gchar (pip)          — game character registry, upstream: PyPI/narugo1992
  2. Anima-Style-Explorer  — style template repo, upstream: ThetaCursed
  3. gchar zh-en bridge   — regenerate from latest gchar data

Usage:
    python scripts/update_resources.py              # update all
    python scripts/update_resources.py --check      # dry-run, report what would change
    python scripts/update_resources.py --skip-anima # skip Anima-Style-Explorer
"""
import json
import os
import subprocess
import sys
import importlib
import socket
from datetime import datetime

sys.stdout.reconfigure(encoding='utf-8')

# ── Paths ───────────────────────────────────────────────────────
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ANIMA_DIR = os.path.join(ROOT, 'third', 'external_sources', 'Anima-Style-Explorer')
BRIDGE_OUTPUT = os.path.join(
    ROOT, 'third', 'sdxl_assets', 'glossary', 'data', 'gchar_zh_en_bridge.json'
)

# ── Game priority ───────────────────────────────────────────────
_GAME_PRIORITY = [
    'starrail', 'genshin', 'fgo', 'arknights', 'bluearchive',
    'nikke', 'pathtonowhere', 'neuralcloud', 'azurlane', 'girlsfrontline',
]
_GCHAR_TIMEOUT = 30


def run(cmd: list[str], cwd: str | None = None) -> tuple[int, str, str]:
    """Run a command, return (exit_code, stdout, stderr)."""
    try:
        r = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, timeout=120)
        return r.returncode, r.stdout.strip(), r.stderr.strip()
    except Exception as e:
        return -1, '', str(e)


# ═══════════════════════════════════════════════════════════════
# Step 1: gchar
# ═══════════════════════════════════════════════════════════════

def get_gchar_version() -> str | None:
    """Return currently installed gchar version, or None."""
    code, out, _ = run([sys.executable, '-m', 'pip', 'show', 'gchar'])
    if code != 0:
        return None
    for line in out.split('\n'):
        if line.startswith('Version:'):
            return line.split(':')[1].strip()
    return None


def check_gchar_update() -> tuple[str | None, str | None]:
    """Check if a newer gchar is available. Returns (current, latest)."""
    current = get_gchar_version()
    if current is None:
        return None, None
    code, out, _ = run([sys.executable, '-m', 'pip', 'index', 'versions', 'gchar'])
    latest = current
    if code == 0:
        for line in out.split('\n'):
            if 'Available versions:' in line:
                # "Available versions: 0.2.0, 0.1.1"
                versions = line.split(':')[1].strip().split(',')[0].strip()
                latest = versions
                break
    return current, latest


def update_gchar(dry_run: bool = False) -> bool:
    """Update gchar via pip. Returns True if updated."""
    current, latest = check_gchar_update()
    print(f'  gchar: installed={current}, available={latest}')

    if current == latest:
        print('  → up to date')
        return False

    if dry_run:
        print(f'  → would update to {latest}')
        return False

    print(f'  → updating to {latest}...')
    code, out, err = run([sys.executable, '-m', 'pip', 'install', '--upgrade', 'gchar'])
    if code == 0:
        new_ver = get_gchar_version()
        print(f'  ✅ updated to {new_ver}')
        return True
    else:
        print(f'  ❌ update failed: {err[:200]}')
        return False


# ═══════════════════════════════════════════════════════════════
# Step 2: Anima-Style-Explorer
# ═══════════════════════════════════════════════════════════════

def check_anima_update() -> tuple[str, str] | None:
    """Check if Anima-Style-Explorer has upstream changes. Returns (local, remote)."""
    if not os.path.isdir(os.path.join(ANIMA_DIR, '.git')):
        print('  Anima-Style-Explorer: not a git repo, skipping')
        return None

    # Fetch
    code, _, err = run(['git', 'fetch', 'origin'], cwd=ANIMA_DIR)
    if code != 0:
        print(f'  Anima-Style-Explorer: fetch failed: {err[:200]}')
        return None

    # Local HEAD
    code, local, _ = run(['git', 'rev-parse', 'HEAD'], cwd=ANIMA_DIR)
    if code != 0:
        return None
    code, remote, _ = run(['git', 'rev-parse', 'origin/HEAD'], cwd=ANIMA_DIR)
    if code != 0:
        return None

    return local[:8], remote[:8]


def update_anima(dry_run: bool = False) -> bool:
    """Update Anima-Style-Explorer via git pull. Returns True if updated."""
    result = check_anima_update()
    if result is None:
        return False

    local, remote = result
    print(f'  Anima-Style-Explorer: local={local}, remote={remote}')

    if local == remote:
        print('  → up to date')
        return False

    if dry_run:
        # Show what commits would be pulled
        code, log, _ = run(
            ['git', 'log', '--oneline', f'{local}..{remote}'], cwd=ANIMA_DIR
        )
        if code == 0 and log:
            for line in log.split('\n'):
                print(f'    would pull: {line}')
        return False

    print('  → pulling...')
    code, out, err = run(['git', 'pull', 'origin', 'HEAD'], cwd=ANIMA_DIR)
    if code == 0:
        print(f'  ✅ updated')
        return True
    else:
        print(f'  ❌ pull failed: {err[:200]}')
        return False


# ═══════════════════════════════════════════════════════════════
# Step 3: gchar bridge regeneration
# ═══════════════════════════════════════════════════════════════

def _register_name(bridge, zh_name, enname, collisions, game_name):
    added = 0
    zh = zh_name.strip()
    if not zh:
        return 0
    if zh not in bridge:
        bridge[zh] = enname
        added += 1
    elif bridge[zh] != enname:
        if zh not in collisions:
            collisions[zh] = []
        collisions[zh].append((game_name, enname))
    bare = zh.split('（')[0].split('(')[0].strip()
    if bare and bare != zh and bare not in bridge:
        bridge[bare] = enname
        added += 1
    return added


def regenerate_bridge(dry_run: bool = False) -> dict | None:
    """Regenerate gchar bridge. Returns new bridge dict, or None on failure."""
    from gchar.games.base.character import list_all_characters

    print('\n  Regenerating bridge...')
    bridge = {}
    collisions = {}
    stats = {}

    old_timeout = socket.getdefaulttimeout()
    socket.setdefaulttimeout(_GCHAR_TIMEOUT)
    try:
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
                    cnname = str(getattr(c, 'cnname', '') or '').strip()
                    count += _register_name(bridge, cnname, enname, collisions, game_name)
                    for cn in (getattr(c, 'cnnames', []) or []):
                        count += _register_name(bridge, str(cn), enname, collisions, game_name)
                stats[game_name] = count
            except Exception as e:
                stats[game_name] = -1
                print(f'    [WARN] {game_name}: {e}', file=sys.stderr)
    finally:
        socket.setdefaulttimeout(old_timeout)

    # Compare with existing
    old_bridge = {}
    if os.path.exists(BRIDGE_OUTPUT):
        with open(BRIDGE_OUTPUT, 'r', encoding='utf-8') as f:
            old_bridge = json.load(f)

    added = {k: v for k, v in bridge.items() if k not in old_bridge}
    removed = {k: v for k, v in old_bridge.items() if k not in bridge}
    changed = {k: (old_bridge[k], bridge[k])
               for k in bridge if k in old_bridge and old_bridge[k] != bridge[k]}

    print(f'    Total mappings: {len(bridge)}')
    if added:
        print(f'    New: +{len(added)}')
        for k, v in sorted(added.items())[:10]:
            print(f'      + {k} → {v}')
        if len(added) > 10:
            print(f'      ... and {len(added) - 10} more')
    if removed:
        print(f'    Removed: -{len(removed)}')
        for k in sorted(removed.keys())[:5]:
            print(f'      - {k}')
        if len(removed) > 5:
            print(f'      ... and {len(removed) - 5} more')
    if changed:
        print(f'    Changed: ~{len(changed)}')
        for k, (old_v, new_v) in sorted(changed.items())[:5]:
            print(f'      ~ {k}: {old_v} → {new_v}')
    if not added and not removed and not changed:
        print('    → no changes from existing')

    if not dry_run:
        with open(BRIDGE_OUTPUT, 'w', encoding='utf-8') as f:
            json.dump(bridge, f, ensure_ascii=False, indent=2)
        file_size = os.path.getsize(BRIDGE_OUTPUT)
        print(f'    Written: {BRIDGE_OUTPUT} ({file_size:,} bytes)')

    return bridge


# ═══════════════════════════════════════════════════════════════
# Main
# ═══════════════════════════════════════════════════════════════

def main():
    import argparse
    parser = argparse.ArgumentParser(description='Update external resources')
    parser.add_argument('--check', action='store_true', help='Dry-run only')
    parser.add_argument('--skip-anima', action='store_true', help='Skip Anima-Style-Explorer')
    parser.add_argument('--skip-gchar', action='store_true', help='Skip gchar pip update')
    parser.add_argument('--skip-bridge', action='store_true', help='Skip bridge regeneration')
    args = parser.parse_args()

    dry = args.check
    label = 'DRY-RUN' if dry else 'UPDATE'
    print(f'═══ {label} {datetime.now().strftime("%Y-%m-%d %H:%M")} ═══')

    changed = False

    # 1. gchar
    if not args.skip_gchar:
        print('\n── gchar (pip) ──')
        if update_gchar(dry_run=dry):
            changed = True

    # 2. Anima-Style-Explorer
    if not args.skip_anima:
        print('\n── Anima-Style-Explorer (git) ──')
        if update_anima(dry_run=dry):
            changed = True

    # 3. Bridge regeneration (always after gchar, or standalone)
    if not args.skip_bridge:
        if not args.skip_gchar:
            print('\n── gchar bridge ──')
        regenerate_bridge(dry_run=dry)

    print(f'\n═══ Done {"(dry-run)" if dry else ""} ═══')
    if dry and changed:
        print('Run without --check to apply updates.')


if __name__ == '__main__':
    main()
