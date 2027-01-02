#!/usr/bin/env bash
# tdd-* プラグインの設定ルート（.claude/skills/_shared-tdd/ を置いたディレクトリ）を探す。
#
# 正本はリポジトリの shared/tdd/find-settings-root.sh。各プラグインの skills/tdd/scripts/ にある同名ファイルは
# scripts/sync-shared-tdd.sh で写したもの。プラグイン側を直接直さない。
#
# 使い方:
#   bash find-settings-root.sh <プラグイン名> [<探し始めるディレクトリ>]
#
# 探し方:
#   1. 探し始めるディレクトリ（既定はカレント）からリポジトリのルートまで上へ辿り、
#      .claude/skills/_shared-tdd/project-settings.md の 1 行目の <!-- tdd-plugin: <名前> --> が
#      このプラグインのものを探す。最も近いものを使う。別のプラグインの設定は読まずに飛ばす
#   2. 上に無ければ、リポジトリのルートから下（スタックのディレクトリが 3 階層下まで。node_modules・vendor・.git・target は除く）を探す。
#      このプラグインのものが 1 つならそれを使い、2 つ以上なら選んでもらう
#
# 出力（1 行 1 項目。最初の行で結果が分かる）:
#   root: <ディレクトリ>            使う設定ルート（リポジトリのルートからの相対。ルートなら "."）
#   found_by: up | down             上へ辿って見つけたか、下を探して見つけたか
#   ambiguous: <ディレクトリ>       このプラグインの設定が複数ある（1 行に 1 つ）
#   unmarked: <ディレクトリ>        印（tdd-plugin）の無い設定。どのプラグインのものか確かめる
#   other: <ディレクトリ> (<名前>)  別のプラグインの設定。読まない。bootstrap はここに書かない
#   none                            このプラグインの設定が無い
#   repo_root: <絶対パス>
# 終了コード: 0 = root が決まった / 2 = none / 3 = ambiguous / 4 = 印の無い設定だけがある
set -uo pipefail

PLUGIN="${1:-}"
START="${2:-$PWD}"
if [ -z "$PLUGIN" ]; then
  echo "usage: find-settings-root.sh <プラグイン名> [<探し始めるディレクトリ>]" >&2
  exit 64
fi
START="$(cd "$START" 2>/dev/null && pwd -P)" || { echo "error: ディレクトリが無い: ${2:-}" >&2; exit 64; }
TOP="$(git -C "$START" rev-parse --show-toplevel 2>/dev/null || echo "$START")"
TOP="$(cd "$TOP" && pwd -P)"
REL="/.claude/skills/_shared-tdd/project-settings.md"

marker() {
  # 1 行目（無ければ先頭 5 行のどこか）の <!-- tdd-plugin: 名前 --> を返す。無ければ空
  sed -n '1,5p' "$1" 2>/dev/null | sed -n 's/.*<!--[[:space:]]*tdd-plugin:[[:space:]]*\([A-Za-z0-9._-]*\)[[:space:]]*-->.*/\1/p' | head -n 1
}
rel() {
  if [ "$1" = "$TOP" ]; then echo "."; else echo "${1#"$TOP"/}"; fi
}

OTHERS=(); UNMARKED=()
note() {
  # 見つけた設定のうち、このプラグインのもの以外を覚えておく（重複は入れない）
  local d="$1" m="$2" x
  if [ -z "$m" ]; then
    for x in "${UNMARKED[@]+"${UNMARKED[@]}"}"; do [ "$x" = "$d" ] && return; done
    UNMARKED+=("$d")
  else
    for x in "${OTHERS[@]+"${OTHERS[@]}"}"; do [ "$x" = "$d ($m)" ] && return; done
    OTHERS+=("$d ($m)")
  fi
}
finish() {
  local x
  for x in "${UNMARKED[@]+"${UNMARKED[@]}"}"; do echo "unmarked: $x"; done
  for x in "${OTHERS[@]+"${OTHERS[@]}"}"; do echo "other: $x"; done
  echo "repo_root: $TOP"
}

# 1. 上へ辿る
d="$START"
while :; do
  if [ -f "$d$REL" ]; then
    m="$(marker "$d$REL")"
    if [ "$m" = "$PLUGIN" ]; then
      echo "root: $(rel "$d")"
      echo "found_by: up"
      finish
      exit 0
    fi
    note "$(rel "$d")" "$m"
  fi
  [ "$d" = "$TOP" ] && break
  parent="$(dirname "$d")"
  # リポジトリの外に出たら止める
  case "$parent/" in "$TOP"/*) d="$parent" ;; *) break ;; esac
done

# 2. 下を探す
MINE=()
while IFS= read -r f; do
  [ -n "$f" ] || continue
  dir="${f%"$REL"}"
  m="$(marker "$f")"
  if [ "$m" = "$PLUGIN" ]; then
    MINE+=("$(rel "$dir")")
  else
    note "$(rel "$dir")" "$m"
  fi
done < <(find "$TOP" -maxdepth 7 \
  \( -name node_modules -o -name vendor -o -name .git -o -name target -o -name worktrees \) -prune -o \
  -path "*$REL" -print 2>/dev/null | sort)

if [ "${#MINE[@]}" -eq 1 ]; then
  echo "root: ${MINE[0]}"
  echo "found_by: down"
  finish
  exit 0
elif [ "${#MINE[@]}" -gt 1 ]; then
  for x in "${MINE[@]}"; do echo "ambiguous: $x"; done
  finish
  exit 3
fi
if [ "${#UNMARKED[@]}" -gt 0 ]; then
  finish
  exit 4
fi
echo "none"
finish
exit 2
