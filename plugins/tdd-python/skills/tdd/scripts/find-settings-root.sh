#!/usr/bin/env bash
# tdd-* プラグインの設定ルート（.claude/skills/_shared-tdd/ を置いたディレクトリ）を探す。
#
# 正本はリポジトリの shared/tdd/find-settings-root.sh。各プラグインの skills/tdd/scripts/ にある同名ファイルは
# scripts/sync-shared-tdd.sh で写したもの。プラグイン側を直接直さない。
#
# 使い方:
#   bash find-settings-root.sh <プラグイン名> [--workflow <workflow_id>] [<探し始めるディレクトリ>]
#
# 探し方:
#   --workflow あり: リポジトリの中から .claude/tdd-workflow/workflow-<id>.json を探し、それを置いた設定ルートを使う
#                    （設定の印がこのプラグインのものであることも確かめる）。別の作業ディレクトリから再開しても見つかる
#   1. 探し始めるディレクトリ（既定はカレント）からリポジトリのルートまで上へ辿り、
#      .claude/skills/_shared-tdd/project-settings.md の先頭の <!-- tdd-plugin: <名前> --> が
#      このプラグインのものを探す。最も近いものを使う。別のプラグインの設定は読まずに飛ばす
#   2. 上に無ければ、リポジトリの中の git が見ているファイル（追跡中と、無視されていない未追跡）から探し、
#      このプラグインのものを候補（candidate）として出す。作業ディレクトリの祖先ではないので、黙っては使わない
#      （同じプラグインを別のスタックで使っているだけかもしれない）。git の管理下でなければ下は探さない
#
# 出力（1 行 1 項目。最初の行で結果が分かる）:
#   root: <ディレクトリ>            使う設定ルート（リポジトリのルートからの相対。ルートなら "."）
#   root_abs: <絶対パス>            同じものの絶対パス。$TDD_ROOT にはこちらを使う
#   found_by: up | workflow         上へ辿って見つけたか、ワークフロー JSON から見つけたか
#   candidate: <ディレクトリ>       作業ディレクトリの祖先ではない場所にある、このプラグインの設定（1 行に 1 つ）
#   unmarked: <ディレクトリ>        印（tdd-plugin）の無い設定。どのプラグインのものか確かめる
#   other: <ディレクトリ> (<名前>)  別のプラグインの設定。読まない。bootstrap はここに書かない
#   none                            このプラグインの設定が無い
#   repo_root: <絶対パス>
# 終了コード: 0 = root が決まった / 2 = none / 4 = 印の無い設定だけがある / 5 = 候補（candidate）がある
#            6 = --workflow の JSON が見つからない
set -uo pipefail

PLUGIN="${1:-}"
[ $# -gt 0 ] && shift
WORKFLOW=""
if [ "${1:-}" = "--workflow" ]; then
  WORKFLOW="${2:-}"
  [ $# -ge 2 ] && shift 2 || shift $#
fi
START_ARG="${1:-$PWD}"
if [ -z "$PLUGIN" ]; then
  echo "usage: find-settings-root.sh <プラグイン名> [--workflow <workflow_id>] [<探し始めるディレクトリ>]" >&2
  exit 64
fi
START="$(cd "$START_ARG" 2>/dev/null && pwd -P)" || { echo "error: ディレクトリが無い: $START_ARG" >&2; exit 64; }
IN_GIT=1
TOP="$(git -C "$START" rev-parse --show-toplevel 2>/dev/null)" || { IN_GIT=0; TOP="$START"; }
TOP="$(cd "$TOP" && pwd -P)"
REL=".claude/skills/_shared-tdd/project-settings.md"

marker() {
  # 先頭 5 行のどこかの <!-- tdd-plugin: 名前 --> を返す。無ければ空
  sed -n '1,5p' "$1" 2>/dev/null | sed -n 's/.*<!--[[:space:]]*tdd-plugin:[[:space:]]*\([A-Za-z0-9._-]*\)[[:space:]]*-->.*/\1/p' | head -n 1
}
rel() {
  if [ "$1" = "$TOP" ]; then echo "."; else echo "${1#"$TOP"/}"; fi
}
abs() {
  if [ "$1" = "." ]; then echo "$TOP"; else echo "$TOP/$1"; fi
}

OTHERS=(); UNMARKED=()
note() {
  # 見つけた設定のうち、このプラグインのもの以外を覚えておく（重複は入れない）
  local d="$1" m="$2" x
  [ -f "$(abs "$d")/$REL" ] || return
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
found() {
  echo "root: $1"
  echo "root_abs: $(abs "$1")"
  echo "found_by: $2"
  finish
  exit 0
}
# git が見ているファイルから、パスの末尾が $1 のものを列挙する（リポジトリのルートからの相対）。
# 既定は追跡中 + 無視されていない未追跡。$2 を付けると無視されている未追跡も入れる（ワークフローの状態は ignore されるため）。
# リポジトリの中に置いた別の worktree（.git を持つディレクトリ）の中には入らない
list_git() {
  {
    git -C "$TOP" ls-files --cached --others --exclude-standard -- "$1" ":(glob)**/$1"
    if [ -n "${2:-}" ]; then
      git -C "$TOP" ls-files --others --ignored --exclude-standard -- "$1" ":(glob)**/$1"
    fi
  } 2>/dev/null | sort -u
}
dir_of() {
  # "<dir>/<suffix>" または "<suffix>" から <dir> を取り出す（ルートなら "."）
  local d="${1%"$2"}"
  d="${d%/}"
  [ -n "$d" ] && echo "$d" || echo "."
}

# 0. --workflow: ワークフロー JSON の置き場所から決める
if [ -n "$WORKFLOW" ]; then
  WF=".claude/tdd-workflow/workflow-$WORKFLOW.json"
  MINE=()
  if [ "$IN_GIT" = 1 ]; then
    while IFS= read -r f; do
      [ -n "$f" ] || continue
      d="$(dir_of "$f" "$WF")"
      m="$(marker "$(abs "$d")/$REL")"
      if [ "$m" = "$PLUGIN" ]; then MINE+=("$d"); else note "$d" "$m"; fi
    done < <(list_git "$WF" ignored)
  elif [ -f "$TOP/$WF" ] && [ "$(marker "$TOP/$REL")" = "$PLUGIN" ]; then
    MINE+=(".")
  fi
  if [ "${#MINE[@]}" -eq 1 ]; then found "${MINE[0]}" workflow; fi
  if [ "${#MINE[@]}" -gt 1 ]; then
    for x in "${MINE[@]}"; do echo "candidate: $x"; done
    finish
    exit 5
  fi
  echo "none"
  finish
  exit 6
fi

# 1. 上へ辿る
d="$START"
while :; do
  if [ -f "$d/$REL" ]; then
    m="$(marker "$d/$REL")"
    [ "$m" = "$PLUGIN" ] && found "$(rel "$d")" up
    note "$(rel "$d")" "$m"
  fi
  [ "$d" = "$TOP" ] && break
  parent="$(dirname "$d")"
  # リポジトリの外に出たら止める
  case "$parent/" in "$TOP"/*) d="$parent" ;; *) break ;; esac
done

# 2. 下を探す（候補として出すだけ）
MINE=()
if [ "$IN_GIT" = 1 ]; then
  while IFS= read -r f; do
    [ -n "$f" ] || continue
    d="$(dir_of "$f" "$REL")"
    m="$(marker "$(abs "$d")/$REL")"
    if [ "$m" = "$PLUGIN" ]; then MINE+=("$d"); else note "$d" "$m"; fi
  done < <(list_git "$REL")
fi

if [ "${#MINE[@]}" -gt 0 ]; then
  for x in "${MINE[@]}"; do echo "candidate: $x"; done
  finish
  exit 5
fi
if [ "${#UNMARKED[@]}" -gt 0 ]; then
  finish
  exit 4
fi
echo "none"
finish
exit 2
