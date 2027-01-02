---
name: tdd-coverage-review
description: TDD 完了後に、対象（pydantic モデル / 関数）× テストカテゴリのマトリクスで pytest テストの抜けを洗い出し、承認されたケースを追加する。/tdd から呼ばれるほか、「テストの網羅性を見て」と頼まれたときにも使う。
argument-hint: <workflow_id>
model: opus
allowed-tools:
  - Bash(bash ${CLAUDE_PLUGIN_ROOT}/skills/tdd/scripts/find-settings-root.sh:*)
  - Bash(bash "${CLAUDE_PLUGIN_ROOT}/skills/tdd/scripts/find-settings-root.sh":*)
  - Read
  - Write
  - Edit
  - Bash(docker:*)
  - Bash(git:*)
  - Grep
  - Glob
  - TaskGet
  - TaskUpdate
examples:
  - input: /tdd-coverage-review tdd-20260613-101500
    description: Review coverage for the completed workflow
---

> `$TDD_ROOT` は設定ルート（`.claude/skills/_shared-tdd/` を置いたディレクトリ）の絶対パス。決め方と使い方は `${CLAUDE_PLUGIN_ROOT}/skills/tdd/references/settings-root.md`。引数にワークフロー ID があれば `bash "${CLAUDE_PLUGIN_ROOT}/skills/tdd/scripts/find-settings-root.sh" tdd-python --workflow <id>` で、無ければ `bash "${CLAUDE_PLUGIN_ROOT}/skills/tdd/scripts/find-settings-root.sh" tdd-python` で決める（`/tdd-python:tdd` の文脈には頼らない）。ワークフロー ID で探して `unmarked:`（exit 4）が返ったら、確かめずに止まり、「`/tdd-python:tdd <workflow_id>` で再開して、設定に印を足してください」と伝える。別のプラグインの設定（1 行目の `<!-- tdd-plugin: … -->` が違うもの）は読まない。コマンドと git は `cd "$TDD_ROOT" && …` で実行し、パスは `$TDD_ROOT` 起点で扱う（ファイル名を出す `git log` / `git diff` には `--relative`）。

TDD 完了後、taskcli のテスト網羅性を「対象 × テストカテゴリ」のマトリクスで分析し、不足テストを追加する。

## 共通契約
このセッションでまだ読んでいない（または compact 後で内容が手元にない）ときだけ Read する。`/tdd-python:tdd` から続けて呼ばれた場合は読み込み済み。
- `$TDD_ROOT/.claude/skills/_shared-tdd/project-settings.md`（現行構成・テストファイル選択表・pytest-cov 未導入）
- `$TDD_ROOT/.claude/skills/_shared-tdd/workflow-schema.md`
- `$TDD_ROOT/.claude/skills/_shared-tdd/commit-convention.md`

> pytest-cov は未導入のため coverage% は使わない。「対象 × カテゴリ」のマトリクスで漏れを検出する。

## 入口ゲート
`current-cycle.json` が存在しないこと（サイクル進行中でない）と `completed_cycles` 非空を確認。進行中なら `/tdd-python:tdd-commit {id}` を案内し中断。

## 1. コンテキスト
`workflow-{id}.json`（`target_module`, `task_title`, `completed_cycles`, `todo_task_id`）を Read。
`completed_cycles` から対象テストファイル・実装ファイルを収集して Read。
schema 系なら `Grep "^class .+\(StrictModel\)"` を `schemas/` に対して実行しモデル一覧を取得。

## 2. マトリクス
各対象（モデル/関数）について、該当するカテゴリのテスト有無を確認：

| カテゴリ | 対象 | 優先度 |
|---|---|---|
| basic roundtrip / json_string | pydantic モデル | 必須 |
| validation_error: missing / extra / type | pydantic モデル | 必須 |
| invariant: naming / value range / model_validator | 該当制約があるモデル | 該当時必須 |
| collection invariant | `validate_*_collection` がある場合 | 条件付き |
| roundtrip after model_copy / extra slip-through | pydantic モデル | 推奨 |
| logic: 正常系 / 異常系 / 境界 | CLI コマンド/storage/IO 関数 | 必須（該当時） |

`{GROUP}_BASIC_CASES` のエントリは basic/json_string をカバー済みとみなす。`def test_*` を Grep して各セルにマッピング。

## 3. ギャップ提案
空セルを優先度で絞り、番号付きで提案コード（`load_json` + 既存 fixture 改変）とともに提示。
```
[a] すべて追加 / [1,3] 番号指定 / [n] 追加しない
```
※「該当時必須/条件付き/推奨」は該当する実装が無ければ提案しない。

## 4. 追加・実行
選択分を対応テストファイルの適切なセクションに追加（既存テストは変更しない＝既存の意味を変えると網羅性の比較が成り立たないため。`load_json` 再利用、新規 fixture は基本作らず既存を改変）。
```bash
cd taskcli && docker compose run --rm app pytest -v
```
全件 pass を確認（既存テストを壊していないこと）。失敗ならテスト側を修正（実装は変えない）。

## 5. コミット + 記録
commit-convention に従い `test: 網羅性レビューで不足テストを追加`（署名はバージョン無し）でコミット。
`workflow-{id}.json` に `coverage_review`（`total_test_cases_before/after`, `added_test_cases`, `commit`, `completed_at`）を記録、`updated_at` 更新。

## 6. サマリ（簡潔）
Before/After テスト数 / カテゴリ別追加内訳 / コミット SHA。→ 自動遷移（tdd が Optimize へ）。
