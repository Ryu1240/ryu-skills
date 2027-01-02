---
name: tdd-commit
description: TDD の Commit フェーズ。完了したサイクルをコミット規約に従ってコミットし、サイクル状態をアーカイブする。通常は /tdd から呼ばれる。
argument-hint: <workflow_id>
allowed-tools:
  - Bash(bash ${CLAUDE_PLUGIN_ROOT}/skills/tdd/scripts/find-settings-root.sh:*)
  - Bash(bash "${CLAUDE_PLUGIN_ROOT}/skills/tdd/scripts/find-settings-root.sh":*)
  - Read
  - Write
  - Edit
  - Bash(git:*)
  - Bash(rm .claude/tdd-workflow/:*)
  - Bash(date:*)
examples:
  - input: /tdd-commit tdd-20260613-101500
    description: Execute Commit phase for the current cycle
---

> `$TDD_ROOT` は設定ルート（`.claude/skills/_shared-tdd/` を置いたディレクトリ）の絶対パス。決め方と使い方は `${CLAUDE_PLUGIN_ROOT}/skills/tdd/references/settings-root.md`。引数にワークフロー ID があれば `bash "${CLAUDE_PLUGIN_ROOT}/skills/tdd/scripts/find-settings-root.sh" tdd-python --workflow <id>` で、無ければ `bash "${CLAUDE_PLUGIN_ROOT}/skills/tdd/scripts/find-settings-root.sh" tdd-python` で決める（`/tdd-python:tdd` の文脈には頼らない）。ワークフロー ID で探して `unmarked:`（exit 4）が返ったら、確かめずに止まり、「`/tdd-python:tdd <workflow_id>` で再開して、設定に印を足してください」と伝える。別のプラグインの設定（1 行目の `<!-- tdd-plugin: … -->` が違うもの）は読まない。コマンドと git は `cd "$TDD_ROOT" && …` で実行し、パスは `$TDD_ROOT` 起点で扱う（ファイル名を出す `git log` / `git diff` には `--relative`）。

TDD の Commit フェーズ。完了サイクルを Git コミットし、サイクル状態をアーカイブする。

## 共通契約
このセッションでまだ読んでいない（または compact 後で内容が手元にない）ときだけ Read する。`/tdd-python:tdd` から続けて呼ばれた場合は読み込み済み。
- `$TDD_ROOT/.claude/skills/_shared-tdd/commit-convention.md`（署名・メッセージ・ステージング・機密チェック規約）
- `$TDD_ROOT/.claude/skills/_shared-tdd/workflow-schema.md`（completed_cycles / current-cycle スキーマ）
- `$TDD_ROOT/.claude/skills/_shared-tdd/project-settings.md`

## 入口ゲート
`current-cycle.json` を Read。`phase=="refactor"`、`refactor_details` 非空、`implementation_files` 非空。違反なら中断し `/tdd-python:tdd-refactor {id}` を案内。
`workflow-{id}.json` を Read（`task_title`, `target_module`, `current_cycle`, `total_cycles`, `cycle_plan`, `completed_cycles`）。

## 0. 中断からの再開判定
前回の tdd-commit がコミットの後で中断していると、`current-cycle.json` は `phase:"refactor"` のまま残る。このままコミットからやり直すとコミットするものが無く、アーカイブをやり直すと `completed_cycles` に同じサイクルが二重に入る。そこで、先にどこまで済んでいるかを判定する。
- `completed_cycles` 末尾の `cycle_number` が `current-cycle.json` の `cycle_number` と同じ → アーカイブまで済んでいる。コミットとアーカイブは飛ばし、「current-cycle.json の削除」から続ける。
- 上に当てはまらず、次の3つがすべて成り立つ → コミットまで済んでいる。HEAD の SHA を今サイクルのコミットとして使い、「アーカイブ」から続ける。
  - `cd "$TDD_ROOT" && git status --short` に、今サイクルのファイル（`test_file_path` / `implementation_files`）の未コミット変更が無い
  - `cd "$TDD_ROOT" && git log -1 --name-only --relative` の HEAD コミットに、それらのファイルが含まれている
  - HEAD のコミット時刻が `current-cycle.json` の `created_at` より後
- どちらでもなければ、中断はコミット前なので通常どおり 1 から進める。一部のファイルだけコミット済みなど判定がつかないときは、状況を提示して停止する。

## 1. 変更確認
`git branch --show-current`（命名規約違反は warning のみ）。`git status --short` / `git diff`。
`current-cycle.json` の `test_file_path`/`implementation_files`/`fixture_files_added` から今サイクルの関連ファイルを特定。

## 2. コミットメッセージ作成
commit-convention に従う（日本語・型プレフィックス・署名はバージョン無し `Co-Authored-By: Claude <noreply@anthropic.com>`）。サイクルの内容を1行サマリ、必要なら詳細箇条書き。`cycle_plan` の該当 `title` を参照。

## 3. 機密チェック → 個別ステージング
commit-convention の機密チェック（`.env`/鍵/PII 等。検出時は停止）。
個別 `git add <path>`（`git add .`/`-A` 禁止）。

## 4. コミット（heredoc）
```bash
git commit -m "$(cat <<'EOF'
{サマリー行}

{詳細（任意）}

Co-Authored-By: Claude <noreply@anthropic.com>
EOF
)"
```
`--no-verify` は使わない（→ commit-convention）。`git log -1 --format="%H %s"` で SHA とサマリーを取得。

## 5. アーカイブ（workflow JSON 更新・スキーマ準拠）
`workflow-{id}.json` を Edit（workflow-schema 準拠）：
- `completed_cycles` に今サイクルを追記（`cycle_number`, `title`, `commit`(SHA), `test_file_path`, `implementation_files`, `fixture_files_added`, `test_details`）。
- `current_cycle` を +1。`updated_at` 更新。`status` は `in_progress`（全完了時は tdd 側 Phase 6 で `done`）。

## 6. current-cycle.json の削除
```bash
cd "$TDD_ROOT" && rm .claude/tdd-workflow/current-cycle.json
```
次サイクルの Red はこのファイルが無いことを入口条件にしている。不在の確認は 7 の検証でまとめて行う。

## 7. 検証（state-machine の Commit 検証ゲートと対応）
- `git log -1 --format="%H"` が空でない。
- `workflow-{id}.json`: `completed_cycles` 末尾 `commit` == 上記 SHA、`current_cycle` == 旧+1。
- `current-cycle.json` 不在。
いずれか失敗なら状態を保存し中断、再実行を案内。

## 8. サマリ（簡潔）
SHA / コミットメッセージ / コミットしたファイル / 進捗 `{current_cycle-1}/{total_cycles}`。
最終サイクルなら「PR 前に全件 pytest を実行する（CI で走らない）」を明記。→ サイクル境界の挙動は tdd（run_mode）に従う。
