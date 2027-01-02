#!/usr/bin/env bash
# shared/tdd/ の正本を、各 tdd-* プラグインの skills/tdd/ に写す。
# プラグインは単体でインストールされ、他のプラグインのファイルを読めないので、同じファイルを各プラグインに同梱する。
# 正本は 1 つにして、写しは手で直さない。
#
#   scripts/sync-shared-tdd.sh           # 写す
#   scripts/sync-shared-tdd.sh --check   # 写しが正本と食い違っていれば一覧を出して終了コード 1（pre-commit から）
set -euo pipefail

root=$(git rev-parse --show-toplevel)
cd "$root"
mode="${1:-sync}"

# 正本 → 各プラグインでの置き場所
pairs=(
  "shared/tdd/settings-root.md:skills/tdd/references/settings-root.md"
  "shared/tdd/find-settings-root.sh:skills/tdd/scripts/find-settings-root.sh"
)

bad=0
for plugin in plugins/tdd-*/; do
  plugin="${plugin%/}"
  [ -f "$plugin/skills/tdd/SKILL.md" ] || continue
  for pair in "${pairs[@]}"; do
    src="${pair%%:*}"; dst="$plugin/${pair#*:}"
    if [ "$mode" = "--check" ]; then
      if ! cmp -s "$src" "$dst"; then
        echo "食い違い: $dst（scripts/sync-shared-tdd.sh で $src から写し直す）" >&2
        bad=1
      fi
    else
      mkdir -p "$(dirname "$dst")"
      cp "$src" "$dst"
      [ "${dst##*.}" = "sh" ] && chmod +x "$dst"
    fi
  done
done

if [ "$mode" = "--check" ]; then
  exit "$bad"
fi
echo "写した: ${pairs[*]%%:*} → plugins/tdd-*/skills/tdd/"
