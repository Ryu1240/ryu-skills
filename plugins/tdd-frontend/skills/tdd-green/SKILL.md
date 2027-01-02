---
name: tdd-green
description: TDD の Green フェーズ。Red で追加した失敗テストを通す最小限の Vue 3 / TypeScript 実装を書く。通常は /tdd から呼ばれる。
argument-hint: <workflow_id>
allowed-tools:
  - Bash(bash ${CLAUDE_PLUGIN_ROOT}/skills/tdd/scripts/find-settings-root.sh:*)
  - Bash(bash "${CLAUDE_PLUGIN_ROOT}/skills/tdd/scripts/find-settings-root.sh":*)
  - Read
  - Write
  - Edit
  - Bash(yarn:*)
  - Bash(npx:*)
  - Bash(npm:*)
  - Grep
  - Glob
  - Bash(date:*)
examples:
  - input: /tdd-green tdd-20260613-101500
    description: Execute Green phase for the current cycle
---

> `$TDD_ROOT` は設定ルート（`.claude/skills/_shared-tdd/` を置いたディレクトリ）の絶対パス。決め方と使い方は `${CLAUDE_PLUGIN_ROOT}/skills/tdd/references/settings-root.md`。引数にワークフロー ID があれば `bash "${CLAUDE_PLUGIN_ROOT}/skills/tdd/scripts/find-settings-root.sh" tdd-frontend --workflow <id>` で、無ければ `bash "${CLAUDE_PLUGIN_ROOT}/skills/tdd/scripts/find-settings-root.sh" tdd-frontend` で決める（`/tdd-frontend:tdd` の文脈には頼らない）。ワークフロー ID で探して `unmarked:`（exit 4）が返ったら、確かめずに止まり、「`/tdd-frontend:tdd <workflow_id>` で再開して、設定に印を足してください」と伝える。別のプラグインの設定（1 行目の `<!-- tdd-plugin: … -->` が違うもの）は読まない。コマンドと git は `cd "$TDD_ROOT" && …` で実行し、パスは `$TDD_ROOT` 起点で扱う（ファイル名を出す `git log` / `git diff` には `--relative`）。

TDD の Green フェーズ。今サイクルの失敗テストを通す最小限の実装を行う。

## 共通契約
このセッションでまだ読んでいない（または compact 後で内容が手元にない）ときだけ Read する。`/tdd-frontend:tdd` から続けて呼ばれた場合は読み込み済み。
- `$TDD_ROOT/.claude/skills/_shared-tdd/project-settings.md`（不変条件）/ `workflow-schema.md` / `state-machine.md`

> 原則: ✅テストを通す最小実装 ❌先回り実装 ❌リファクタ（次フェーズ）❌新規テスト追加。

## 入口ゲート
`current-cycle.json` を Read。`phase=="red"`、`test_details.error_type` 非空。違反なら `/tdd-frontend:tdd-red {id}` 案内し中断。

## 1. 失敗の特定
`current-cycle.json` の `error_type` と `test_file_path`（Read）から、不足実装（component/composable/store/util/型/export）を特定。

## 2. 実装（最小）

### Vue / TS — 必須パターン
- Composition API + `<script setup>` を既存慣習に合わせて使用。型は明示（`defineProps<...>()` / `defineEmits<...>()`）。
- composable は `use*` 命名・純粋なロジック（reactive な返り値）。副作用は最小限。
- store（Pinia） は `defineStore`。state/getter/action を最小限で。
- API 連携: 実装は API クライアント経由。テストを通すための正常系 MSW handler（`src/testUtils/mocks/handlers/...`）を用意（テスト側は異常系を `server.use(...)` で上書き）。
- 実装していない分岐・props・状態は先行定義しない（最小実装）。

## 3. テスト pass 確認
- `yarn test {spec_path}`（または `npx vitest run {spec_path}`）

全件 pass を確認。典型的失敗と対処: role/要素が見つからない（アクセシブルな markup になっているか）, 値の不一致（reactive の更新漏れ）, MSW handler 未登録（fetch 失敗）, Pinia 未初期化。
最大3回までリトライ。超えたら state-machine 停止条件#6 として報告。

## 4. 状態更新
`current-cycle.json` を Edit: `phase:"green"`, `test_details`(passed/total/failed:0), `implementation_files`(非空), `retry_count`。

## 5. サマリ（簡潔）
実装した component/composable/store/util / MSW handler の有無 / 全 pass（リトライ回数）/ 次は Refactor。→ 自動遷移。

## 注意
- 型を握りつぶさない: `any` や `@ts-ignore` で通さない。型エラーは実装で解消（必要なら `yarn typecheck` で確認）。
- i18n キーやルーティング定義など、テストが要求する最小分だけ追加する。
