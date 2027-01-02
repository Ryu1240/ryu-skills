---
name: tdd-coverage-review
description: TDD 完了後に、対象（endpoint / model など）× テストカテゴリのマトリクスで RSpec テストの抜けを洗い出し、承認されたケースを追加する。/tdd から呼ばれるほか、「テストの網羅性を見て」と頼まれたときにも使う。
argument-hint: <workflow_id>
model: opus
allowed-tools:
  - Bash(bash ${CLAUDE_PLUGIN_ROOT}/skills/tdd/scripts/find-settings-root.sh:*)
  - Bash(bash "${CLAUDE_PLUGIN_ROOT}/skills/tdd/scripts/find-settings-root.sh":*)
  - Read
  - Write
  - Edit
  - Bash(bundle:*)
  - Bash(docker:*)
  - Bash(git:*)
  - Grep
  - Glob
  - TaskGet
  - TaskUpdate
examples:
  - input: /tdd-coverage-review tdd-20260613-101500
    description: Review test coverage for the completed workflow
---

> `$TDD_ROOT` は設定ルート（`.claude/skills/_shared-tdd/` を置いたディレクトリ）の絶対パス。決め方と使い方は `${CLAUDE_PLUGIN_ROOT}/skills/tdd/references/settings-root.md`。引数にワークフロー ID があれば `bash "${CLAUDE_PLUGIN_ROOT}/skills/tdd/scripts/find-settings-root.sh" tdd-rails --workflow <id>` で、無ければ `bash "${CLAUDE_PLUGIN_ROOT}/skills/tdd/scripts/find-settings-root.sh" tdd-rails` で決める（`/tdd-rails:tdd` の文脈には頼らない）。ワークフロー ID で探して `unmarked:`（exit 4）が返ったら、確かめずに止まり、「`/tdd-rails:tdd <workflow_id>` で再開して、設定に印を足してください」と伝える。別のプラグインの設定（1 行目の `<!-- tdd-plugin: … -->` が違うもの）は読まない。コマンドと git は `cd "$TDD_ROOT" && …` で実行し、パスは `$TDD_ROOT` 起点で扱う（ファイル名を出す `git log` / `git diff` には `--relative`）。

TDD 完了後、sales-hub のテスト網羅性を「対象 × テストカテゴリ」のマトリクスで分析し、不足を追加する。

## 共通契約
このセッションでまだ読んでいない（または compact 後で内容が手元にない）ときだけ Read する。`/tdd-rails:tdd` から続けて呼ばれた場合は読み込み済み。
- `$TDD_ROOT/.claude/skills/_shared-tdd/project-settings.md`（テストコマンド）/ `workflow-schema.md` / `commit-convention.md`

## 入口ゲート
`current-cycle.json` が存在しないこと（サイクル進行中でない）と `completed_cycles` 非空を確認。進行中なら `/tdd-rails:tdd-commit {id}` を案内し中断。

## 1. コンテキスト
`workflow-{id}.json`（`task_title`, `completed_cycles`, `todo_task_id`）を Read。対象テスト・実装ファイルを Read。
`bundle exec rails routes | grep -i {resource}` でエンドポイント一覧を取得。

## 2. マトリクス

| カテゴリ | 優先度 |
|---|---|
| 正常系: ステータスコード | 必須 |
| 正常系: OpenAPI スキーマ（`assert_response_schema_confirm`） | 必須 |
| 正常系: テナント分離（現テナントのデータのみ） | 必須 |
| 正常系: レスポンスボディ / 空結果 / 関連データ | 推奨/条件付き |
| 異常系: 404（存在しない） / 422（バリデーション） / 重複 | 必須/条件付き |
| 権限: Pundit 拒否 / 未認証 401 | 該当時必須 |
| モデル: validation（presence/uniqueness） / 論理削除（acts_as_paranoid） | 推奨/条件付き |

各テストファイルの `it` を Grep して各セルにマッピング。

## 3. ギャップ提案
空セルを優先度で絞り、番号付きで提案（対象・カテゴリ・ファイル）。「該当時必須/条件付き」は該当実装が無ければ提案しない。
```
[a] すべて追加 / [1,3] 番号指定 / [n] 追加しない
```

## 4. 追加・実行
選択分を対応テストファイルの適切な context（正常系/異常系）に追加（既存は変更しない。factory/let も必要に応じ追加。multi-tenant 文脈を維持）。
- `bundle exec rspec {paths}`
全件 pass を確認（既存を壊していないこと）。

## 5. コミット + 記録
commit-convention に従い `test: 網羅性レビューで不足テストを追加`（署名はバージョン無し）でコミット（hook 準拠）。
`workflow-{id}.json` に `coverage_review`（before/after/added/commit/completed_at）を記録、`updated_at` 更新。

## 6. サマリ（簡潔）
Before/After テスト数 / カテゴリ別追加 / コミット SHA。→ 自動遷移（tdd が Optimize へ）。

## 注意
既存テストは変更しない（追加のみ。既存の意味を変えると網羅性の比較が成り立たない）。各テストは独立（順序非依存・個別実行可）。
