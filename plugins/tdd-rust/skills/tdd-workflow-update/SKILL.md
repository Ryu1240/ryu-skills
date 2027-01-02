---
name: tdd-workflow-update
description: 進行中の TDD ワークフロー JSON を自然言語の指示で更新する（未消化サイクルの追加・削除・修正、run_mode の切替など）。完了済みサイクルと進行中サイクルは保護する。「サイクルを追加して」「ここから一気通貫で」と頼まれたときに使う。
argument-hint: <workflow_id> <update-instructions>
allowed-tools:
  - Bash(bash ${CLAUDE_PLUGIN_ROOT}/skills/tdd/scripts/find-settings-root.sh:*)
  - Bash(bash "${CLAUDE_PLUGIN_ROOT}/skills/tdd/scripts/find-settings-root.sh":*)
  - Read
  - Write
  - Edit
  - AskUserQuestion
  - Bash(date:*)
  - Bash(jq:*)
  - Glob
examples:
  - input: /tdd-workflow-update tdd-20260613-101500 サイクル5を削除
    description: 未消化の cycle_plan エントリを削除（承認後）
  - input: /tdd-workflow-update tdd-20260613-101500 409 の残高不足ケースを追加
    description: cycle_plan に新サイクルを追加
  - input: /tdd-workflow-update tdd-20260613-101500 ここから一気通貫で
    description: run_mode を auto に切替
---

> `$TDD_ROOT` は設定ルート（`.claude/skills/_shared-tdd/` を置いたディレクトリ）の絶対パス。決め方と使い方は `${CLAUDE_PLUGIN_ROOT}/skills/tdd/references/settings-root.md`。引数にワークフロー ID があれば `bash "${CLAUDE_PLUGIN_ROOT}/skills/tdd/scripts/find-settings-root.sh" tdd-rust --workflow <id>` で、無ければ `bash "${CLAUDE_PLUGIN_ROOT}/skills/tdd/scripts/find-settings-root.sh" tdd-rust` で決める（`/tdd-rust:tdd` の文脈には頼らない）。ワークフロー ID で探して `unmarked:`（exit 4）が返ったら、確かめずに止まり、「`/tdd-rust:tdd <workflow_id>` で再開して、設定に印を足してください」と伝える。別のプラグインの設定（1 行目の `<!-- tdd-plugin: … -->` が違うもの）は読まない。コマンドと git は `cd "$TDD_ROOT" && …` で実行し、パスは `$TDD_ROOT` 起点で扱う（ファイル名を出す `git log` / `git diff` には `--relative`）。

進行中の ledger-core TDD ワークフロー JSON を自然言語の指示で動的に更新する。未消化部分のみ書き換え、進行中サイクル・完了済みサイクルは保護する。

## 共通契約
このセッションでまだ読んでいない（または compact 後で内容が手元にない）ときだけ Read する。`/tdd-rust:tdd` から続けて呼ばれた場合は読み込み済み。
- `$TDD_ROOT/.claude/skills/_shared-tdd/workflow-schema.md`（正準スキーマ・キー名固定・保護対象/編集対象の定義）
- `$TDD_ROOT/.claude/skills/_shared-tdd/project-settings.md`

## 編集対象 / 保護対象（workflow-schema 準拠）

| 編集可能 | 保護（書き換えない） |
|---|---|
| `cycle_plan[]` の未消化エントリ（`cycle > current_cycle`、または `== current_cycle` かつ `current-cycle.json` が存在する＝進行中） | `completed_cycles[]` 全件 |
| `user_instructions`（追記マージ） | `current_cycle` |
| `run_mode`（`phase-stop`↔`auto`） | `created_at` / `total_cycles`（cycle 追加/削除時のみ ±1 可） |
| `task_content`（明示指示時のみ。旧値を `task_content_history[]` に append） | 完了済み `cycle_plan` エントリ / `commit` |
| `patterns`（既存コード再観察で更新が必要な場合のみ。例: `test_location` を `tests/` に切替、`is_async` の修正） | 別ファイル `current-cycle.json`（常に read-only） / `schema_version` / `workflow_id` / `settings_root` |
| `updated_at`（毎回更新） | |

## Step 1: 検証
`$0` が `tdd-\d{8}-\d{6}` 形式。`$1` 以降（指示）が非空。`$TDD_ROOT/.claude/tdd-workflow/workflow-{$0}.json` 存在（無ければ Glob で候補提示し中断）。

## Step 2: 読込（read-only）
`workflow-{$0}.json` と（あれば）`current-cycle.json` を Read。`completed_cycles`/`current_cycle`/`cycle_plan`/`user_instructions`/`run_mode`/`task_content`/`patterns` を把握。未消化サイクルを判定。

## Step 3: 提案 diff の構築
指示を解釈して操作を提案（cycle_plan の未消化エントリ 追加/削除/修正、user_instructions 追記、run_mode 切替、task_content 上書き）。
- 削除: 該当エントリを除外し、後続の未消化エントリの `cycle` を詰めて再採番、`total_cycles` −1（`current_cycle` は `cycle_plan` の添字として使われるため欠番を作らない。TODO も同期）。
- 追加: 末尾に追加（`cycle` = 既存最大+1）、`total_cycles` +1（`cycle_plan` 長 == `total_cycles` を維持）。
- 修正: 該当の `title`/`kind` を書換。
diff を提示（編集内容 + 保護対象を明示）。

> テスト実行コマンド（`-p` のクレート名・sqlx のコンパイル方式）やレイヤー構成の変更指示は workflow ではなく共通設定の話。`/tdd-rust:tdd-project-settings-update` を案内する（このスキルでは扱わない）。

## Step 4: 承認ゲート（必須）
AskUserQuestion で `[適用] / [キャンセル] / [部分適用]`。[適用] のときのみ Step 5。[部分適用] は変更ごとに再質問。[キャンセル] は何も書かず終了。

## Step 5: 書込（承認後のみ）
1. Read で現状の workflow JSON 全文取得 → メモリ展開。
2. 編集対象キーのみ書換、保護対象は元の値をそのままコピー。`updated_at` を `date -u +%Y-%m-%dT%H:%M:%SZ` で更新。Write で上書き。
3. 保護チェック: 書込後に Read し直し、保護対象が更新前と完全一致を確認。不一致なら `git checkout HEAD -- ...`（追跡されている場合）か手動復元を案内。

## Step 6: 完了サマリ
変更フィールド / 保護フィールド / `次: /tdd-rust:tdd {$0}` を表示。

## 起動可能タイミング
`planning_done` / `red` / `green` / `refactor` / `commit`（当該サイクルは完了扱いで保護）/ `coverage-review` / `optimize` のいずれでも可。
進行中 `current-cycle.json` と `completed_cycles[]` は常に read-only。
