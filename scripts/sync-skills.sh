#!/usr/bin/env bash
# 从 Agent-Skills 拉取 L-Port 运行时技能到 dsh/profile/lport/skills。
# 用法：bash scripts/sync-skills.sh
# 可选：AGENT_SKILLS_DIR=/path/to/Agent-Skills
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "$SCRIPT_DIR/.." && pwd)"
SRC="${AGENT_SKILLS_DIR:-$REPO_ROOT/../../Agent-Skills}"
DEST="${LPORT_SKILLS_DIR:-$REPO_ROOT/dsh/profile/lport/skills}"
MANIFEST="$REPO_ROOT/dsh/profile/lport/skills.list"

fail() {
  echo "sync-skills: $*" >&2
  exit 1
}

[ -f "$MANIFEST" ] || fail "缺少清单 $MANIFEST"
[ -d "$SRC/skills" ] || fail "找不到 Agent-Skills 技能目录：$SRC/skills"
SRC="$(cd "$SRC" && pwd)"
git -C "$SRC" rev-parse --is-inside-work-tree >/dev/null 2>&1 \
  || fail "不是 Git 仓库：$SRC"

mkdir -p "$DEST"
find "$DEST" -mindepth 1 -maxdepth 1 -type d -exec rm -rf -- {} +

count=0
seen=" "
while IFS= read -r raw || [ -n "$raw" ]; do
  line="${raw%%#*}"
  line="$(printf '%s' "$line" | sed -e 's/^[[:space:]]*//' -e 's/[[:space:]]*$//')"
  [ -z "$line" ] && continue

  case "$line" in
    /*|*..*) fail "清单路径不合法：$line" ;;
  esac
  case "$seen" in
    *" $line "*) fail "清单重复：$line" ;;
  esac
  seen="$seen$line "

  src="$SRC/skills/$line"
  name="${line##*/}"
  [ -f "$src/SKILL.md" ] || fail "缺少 SKILL.md：$src"
  [ ! -e "$DEST/$name" ] || fail "同名技能冲突：$name"

  cp -a "$src" "$DEST/$name"
  count=$((count + 1))
done < "$MANIFEST"

[ "$count" -gt 0 ] || fail "清单为空"

commit="$(git -C "$SRC" rev-parse --short HEAD)"
dirty=""
if [ -n "$(git -C "$SRC" status --porcelain -- skills)" ]; then
  dirty="-dirty"
  echo "sync-skills: 警告：Agent-Skills 有未提交的技能改动，已按当前工作树同步" >&2
fi

{
  printf 'source=%s\n' "$SRC"
  printf 'commit=%s%s\n' "$commit" "$dirty"
  printf 'synced_at=%s\n' "$(date -Iseconds)"
} > "$DEST/.source"

echo "sync-skills: 已同步 $count 个技能 -> $DEST（$commit$dirty）"
