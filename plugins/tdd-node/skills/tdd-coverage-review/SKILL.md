---
name: tdd-coverage-review
description: TDD 完了後に、対象（エンドポイント / service など）× テストカテゴリのマトリクスで Vitest テストの抜けを洗い出し、承認されたケースを追加する。/tdd から呼ばれるほか、「テストの網羅性を見て」と頼まれたときにも使う。
argument-hint: <workflow_id>
model: opus
allowed-tools:
  - Bash(bash ${CLAUDE_PLUGIN_ROOT}/skills/tdd/scripts/find-settings-root.sh:*)
  - Bash(bash "${CLAUDE_PLUGIN_ROOT}/skills/tdd/scripts/find-settings-root.sh":*)
  - Read
  - Write
  - Edit
  - Bash(yarn:*)
  - Bash(npx:*)
  - Bash(npm:*)
  - Bash(pnpm:*)
  - Bash(git:*)
  - Grep
  - Glob
  - TaskGet
  - TaskUpdate
examples:
  - input: /tdd-coverage-review tdd-20260613-101500
    description: Review test coverage for the completed workflow
---

> `$TDD_ROOT` は設定ルート（`.claude/skills/_shared-tdd/` を置いたディレクトリ）の絶対パス。決め方と使い方は `${CLAUDE_PLUGIN_ROOT}/skills/tdd/references/settings-root.md`。引数にワークフロー ID があれば `bash "${CLAUDE_PLUGIN_ROOT}/skills/tdd/scripts/find-settings-root.sh" tdd-node --workflow <id>` で、無ければ `bash "${CLAUDE_PLUGIN_ROOT}/skills/tdd/scripts/find-settings-root.sh" tdd-node` で決める（`/tdd-node:tdd` の文脈には頼らない）。ワークフロー ID で探して `unmarked:`（exit 4）が返ったら、確かめずに止まり、「`/tdd-node:tdd <workflow_id>` で再開して、設定に印を足してください」と伝える。別のプラグインの設定（1 行目の `<!-- tdd-plugin: … -->` が違うもの）は読まない。コマンドと git は `cd "$TDD_ROOT" && …` で実行し、パスは `$TDD_ROOT` 起点で扱う（ファイル名を出す `git log` / `git diff` には `--relative`）。

TDD 完了後、order-api のテスト網羅性を「対象 × テストカテゴリ」のマトリクスで分析し、不足を追加する。

## 共通契約
このセッションでまだ読んでいない（または compact 後で内容が手元にない）ときだけ Read する。`/tdd-node:tdd` から続けて呼ばれた場合は読み込み済み。
- `$TDD_ROOT/.claude/skills/_shared-tdd/project-settings.md`（テストコマンド・レイヤー構成）/ `workflow-schema.md` / `commit-convention.md`

## 入口ゲート
`current-cycle.json` が存在しないこと（サイクル進行中でない）と `completed_cycles` 非空を確認。進行中なら `/tdd-node:tdd-commit {id}` を案内し中断。

## 1. コンテキスト
`workflow-{id}.json`（`task_title`, `completed_cycles`, `patterns`, `todo_task_id`）を Read。対象テスト・実装ファイルを Read。
実装から公開インターフェイスを列挙してマトリクスの行にする（route ならエンドポイント×メソッド、service なら公開メソッド、schema なら各フィールド）。
`yarn coverage` を実行し、未到達行の手がかりにする（数値目標ではなく抜けの発見に使う）。

## 2. マトリクス

| カテゴリ | 優先度 |
|---|---|
| 正常系: ステータスコードとレスポンス body | 必須 |
| 正常系: 主要な分岐バリエーション | 必須 |
| バリデーション: Zod の必須/型/範囲違反 → 400 | 必須 |
| 異常系: 不存在 404 / 競合・重複 409 | 該当時必須 |
| 認証・認可: 未認証 401 / 権限不足 403 | 該当時必須 |
| 外部依存の失敗: API エラー・タイムアウト（MSW 注入） | 該当時必須 |
| DB: ユニーク制約違反・トランザクションのロールバック | 該当時必須 |
| 境界値: 0件 / 1件 / ページネーション上限 / 最大長 | 必須 |
| 冪等性・並行性: 再実行・同時更新 | 該当時推奨 |
| service: 業務エラー（専用エラークラス）の送出 | 該当時必須 |

各テストファイルの `it(` を Grep して各セルにマッピング。

## 3. ギャップ提案
空セルを優先度で絞り、番号付きで提案（対象・カテゴリ・追加先ファイル・理由）。「該当時必須」は該当実装（認可・外部 API・DB 制約）が無ければ提案しない。
```
[a] すべて追加 / [1,3] 番号指定 / [n] 追加しない
```

## 4. 追加・実行
選択分を対応テストファイルの適切な `describe` に追加（既存は変更しない。ファクトリ / MSW handler も必要に応じ追加）。
独立性を維持: DB はロールバック、`vi.restoreAllMocks()`、`server.resetHandlers()`。
```bash
yarn vitest run {paths}
```
全件 pass を確認（既存を壊していないこと）。

## 5. コミット + 記録
commit-convention に従い `test: 網羅性レビューで不足テストを追加`（署名はバージョン無し）でコミット（hook 準拠）。
`workflow-{id}.json` に `coverage_review`（before/after/added/commit/completed_at）を記録、`updated_at` 更新。

## 6. サマリ（簡潔）
Before/After テスト数 / カテゴリ別追加 / コミット SHA。→ 自動遷移（tdd が Optimize へ）。

## 注意
既存テストは変更しない（追加のみ。既存の意味を変えると網羅性の比較が成り立たない）。各テストは独立（順序非依存・単一実行可）。
カバレッジ数値の追求が目的ではない — 意味のあるケースを足す（数値のためだけのテストは追加しない）。
