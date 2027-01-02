---
name: tdd
description: Next.js（App Router）+ React + TypeScript（Vitest + React Testing Library）向けの TDD オーケストレーター。計画 → Red/Green/Refactor/Commit のサイクル → 網羅性レビュー → テスト最適化までを同じセッションで進める。「TDD で実装して」「テストファーストで進めて」と頼まれたとき、または進行中の TDD ワークフローを再開するときに使う。Notion のタスク URL からも計画できる。
argument-hint: <task_url_or_text_or_workflow_id>[ -- <additional_instructions>] [--phase=red|green|refactor|commit|coverage-review|optimize] [--auto|--phase-stop]
model: opus
allowed-tools:
  - Bash(bash ${CLAUDE_PLUGIN_ROOT}/skills/tdd/scripts/find-settings-root.sh:*)
  - Bash(bash "${CLAUDE_PLUGIN_ROOT}/skills/tdd/scripts/find-settings-root.sh":*)
  - Skill
  - ToolSearch
  - TaskCreate
  - TaskUpdate
  - TaskGet
  - TaskList
  - Read
  - Write
  - Edit
  - Bash(date:*)
  - Bash(git:*)
  - Bash(mkdir .claude/tdd-workflow/:*)
  - Bash(mv .claude/tdd-workflow/:*)
  - Grep
  - Glob
examples:
  - input: /tdd https://www.notion.so/task-id
    description: Notion タスクから計画（JSON を書き出して承認を待ち、承認されたら同じセッションで Red へ進む）
  - input: /tdd "予約フォームに日付の重複チェックを追加し、重複時はエラーを表示する" -- 料金計算は lib/ の純粋関数に切り出す
    description: Plan phase from free-text with additional instructions
  - input: /tdd
    description: 引数なし。進行中ワークフローがあれば再開を提案、無ければ会話文脈から計画
  - input: /tdd tdd-20260613-101500
    description: 既存ワークフローの実行（current_cycle から継続、既定はフェーズ停止）
  - input: /tdd tdd-20260613-101500 --auto
    description: 一気通貫モードで実行（承認ゲートは Claude が代行レビュー、逸脱時のみ停止）
---

> `$TDD_ROOT` は設定ルート（`.claude/skills/_shared-tdd/` を置いたディレクトリ）の絶対パス。決め方と使い方は `${CLAUDE_PLUGIN_ROOT}/skills/tdd/references/settings-root.md`。引数にワークフロー ID があれば `bash "${CLAUDE_PLUGIN_ROOT}/skills/tdd/scripts/find-settings-root.sh" tdd-nextjs --workflow <id>` で、無ければ `bash "${CLAUDE_PLUGIN_ROOT}/skills/tdd/scripts/find-settings-root.sh" tdd-nextjs` で決める（`/tdd-nextjs:tdd` の文脈には頼らない）。別のプラグインの設定（1 行目の `<!-- tdd-plugin: … -->` が違うもの）は読まない。コマンドと git は `cd "$TDD_ROOT" && …` で実行し、パスは `$TDD_ROOT` 起点で扱う（ファイル名を出す `git log` / `git diff` には `--relative`）。

booking-web（Next.js App Router のフロントエンド）に対して、完全な TDD ワークフロー（Plan → Red→Green→Refactor→Commit → Coverage Review → Optimize）を実行する。

## 共通契約（単一情報源）
起動時に Read する。以降のフェーズスキルは同じセッション内でこの内容を使い回す。
- `$TDD_ROOT/.claude/skills/_shared-tdd/project-settings.md` — 置き場の方針・パス・テストコマンド・不変条件・CI/hook
- `$TDD_ROOT/.claude/skills/_shared-tdd/workflow-schema.md` — 状態 JSON の正準スキーマ（キー名固定）
- `$TDD_ROOT/.claude/skills/_shared-tdd/state-machine.md` — フェーズ遷移・2モード・承認ゲート・停止条件
- `$TDD_ROOT/.claude/skills/_shared-tdd/commit-convention.md` — コミット規約・署名・hook 準拠

---

## Phase 0: Project Settings 確認（自動）

### 0-0. 設定ルートを決める

`${CLAUDE_PLUGIN_ROOT}/skills/tdd/references/settings-root.md` を Read し、その「決め方」で `$TDD_ROOT`（絶対パス）と `settings_root`（リポジトリのルートからの相対）を決める。
- 引数がワークフロー ID（`tdd-YYYYMMDD-HHMMSS`）なら `bash "${CLAUDE_PLUGIN_ROOT}/skills/tdd/scripts/find-settings-root.sh" tdd-nextjs --workflow <id>`。ワークフロー JSON の置き場所から決まるので、別の作業ディレクトリから再開しても見つかる。見つからなければ（exit 6）ID を確かめてもらう（停止）。`unmarked:`（exit 4）なら、JSON はあるがそこの設定に印が無い（この仕組みより前の設定）ので、下の `unmarked:` と同じく確かめる（印は必須。足すのを断られたら続行しない）
- それ以外は `bash "${CLAUDE_PLUGIN_ROOT}/skills/tdd/scripts/find-settings-root.sh" tdd-nextjs`。作業ディレクトリから上へ辿って最も近い、このプラグイン（`tdd-nextjs`）の設定を使い、別のプラグインの設定（`other:`）は読まない
- `none` なら下の 1（不在）へ。`candidate:` は別の場所にあるこのプラグインの設定なので、候補を見せて「どれを使うか / このスタック用に bootstrap するか」を聞く（停止）。印の無い設定（`unmarked:`）は見出しを見せて確かめる（停止）。このプラグインのものなら 1 行目に印を足してから続ける（印は必須。断られたら続行しない。印が無いと、ワークフロー ID から探すフェーズスキルが毎回止まる）。「このプラグインのものではない」と答えられたら、`candidate:` も並んでいれば次にそれを見せ、bootstrap に進むときにその答えも渡す（祖先の印の無い設定は、スクリプトが `candidate:` より先に 1 行目に出す）

引数解析・以降のすべてのフェーズに先立って実行する。`$TDD_ROOT/.claude/skills/_shared-tdd/project-settings.md` を Read し、次のいずれかなら bootstrap を提案して停止する：

1. 不在:
   ```
   ⚠️ `$TDD_ROOT/.claude/skills/_shared-tdd/project-settings.md` が見つかりません。
   このプロジェクト用の TDD 設定を生成しますか？
   [y] /tdd-nextjs:tdd-bootstrap を実行 / [n] 中断
   ```
   - `[y]` → `Skill(tdd-nextjs:tdd-bootstrap)` を起動。完了後に Phase 0 から再実行。
   - `[n]` → 中断（Phase 1 以降へは進まない）。

2. サンプル設定のまま: 内容に `booking-web` というリポ名が含まれていれば「サンプル既定値」と判定。
   ```
   ⚠️ project-settings.md がサンプル設定（booking-web）のままです。
   このプロジェクト用に書き換えますか？
   [y] /tdd-nextjs:tdd-bootstrap を実行 / [s] このまま続行 / [n] 中断
   ```
   - `[y]` → `Skill(tdd-nextjs:tdd-bootstrap)` 起動。完了後 Phase 0 から再実行。
   - `[s]` → 警告を残したまま引数解析へ進む（既定値ベースで動作。パスが空振りする可能性あり）。
   - `[n]` → 中断。

3. カスタマイズ済み（リポ名が `booking-web` を含まない、または bootstrap 生成済み）→ そのまま引数解析へ進む。

> `--phase=...` 指定時も Phase 0 は実行する（コミット・コマンドの参照解決に project-settings が必要なため）。

---

## 引数解析

### Step 0: `--` 分割とフラグ抽出
- 引数全体を最初の ` -- ` で `primary` と `additional_instructions` に2分割（無ければ後者 None）。
- `--auto` → `run_mode="auto"`、`--phase-stop` → `run_mode="phase-stop"`（既定）。`--phase=...` を抽出。
- `additional_instructions` 非 None なら計画時に `user_instructions` へ即保存し対話質問(3-2b)を SKIP。

### ケース判定

| primary | additional | ルート |
|---|---|---|
| `notion.so` を含む URL | — | 計画（Phase 1a→2→3） |
| URL でも workflow_id でもない自由テキスト | — | 計画（Phase 1b→2→3） |
| 空（引数なし） | — | 再開検出 → 無ければ Phase 1c |
| `tdd-YYYYMMDD-HHMMSS` 形式 | None | 実行（Phase 4、`current_cycle` 継続） |
| `tdd-...` 形式 | 非 None | 動的更新: `Skill(tdd-nextjs:tdd-workflow-update, …)` で起動 → 承認後に再読込して Phase 4 継続 |
| `--phase=coverage-review` / `=optimize` | — | 該当フェーズのみ |

### 引数なし時の再開検出
`Glob $TDD_ROOT/.claude/tdd-workflow/workflow-*.json` で `status` が `"in_progress"` または `"planning_done"`（最初のコミット前に中断したもの。計画の承認前に中断したものも含む）のものを `updated_at` 降順に探し、あれば最新を提示して再開可否を問う（停止）。無ければ Phase 1c。

---

## Phase 1: タスク仕様の取得（計画ルートのみ）

### 1a. Notion URL
1. ToolSearch でキーワード解決: `query: "notion-fetch"` を実行し、利用可能な `*notion-fetch` ツールを得る（サーバー ID はハードコードしない）。
2. 解決したツールで取得。`page_id` は URL から: `?` 以降除去 → 32桁 hex 抽出 → `8-4-4-4-12` 形式に整形。
3. タイトル / 内容 / 技術的制約 を抽出し `$TDD_ROOT/.claude/tdd-workflow/notion-context-{page_id}.json` にキャッシュ。

### 1b. 自由テキスト
引数全体をタスク仕様に。タイトルは冒頭から自動生成（最大60字）。

### 1c. 引数なし
会話文脈・開いているファイルから推定し、提示して確認（停止）。`[m]` なら再入力。

### 1-3. workflow_id 生成
`date +%Y%m%d-%H%M%S` → `workflow_id = tdd-{timestamp}`。

---

## Phase 2: 既存コード分析 + テスト種別の判定（計画ルートのみ）

- テスト種別の判定: タスク内容から、どこでテストするかを決める（`patterns.test_kind`。project-settings の「置き場の方針」に従う）。
  - 計算・整形・判定・変換 → `lib`（純粋関数。node 環境）
  - データ取得・更新・キャッシュ（TanStack Query）・画面をまたがない状態 → `hook`
  - 表示・ユーザー操作・フォーム・ローディング/エラー/空状態の出し分け → `component`（Client Component）
  - フォーム送信のサーバー側処理・`revalidatePath` / `redirect` → `server-action`
  - `app/api/**/route.ts` の入出力 → `route-handler`
  - fetch の組み立て・トークン付与・エラー変換 → `api-client`
  - Server Component（`page.tsx` / `layout.tsx`）にしか置き場が無いロジックは、`lib/` の関数か Client Component / hook に切り出す前提で計画する（Server Component そのものは単体テストしない）。
  - 複数の種別に跨る場合はサイクルを分ける（1サイクル=1種別が原則。`lib` の計算と `component` の表示を同じ `it` で検証しない）。
  - ページ遷移・middleware・実際のログインなど単体テストに乗らないものは cycle_plan に入れず、計画承認時に「E2E 側」として列挙する。
- project-settings の構成に従い、Grep/Glob で既存テスト（`*.test.ts(x)`）・`vitest.setup.ts`・`renderWithProviders` などのテストヘルパ・ファクトリ・MSW handler・実装を探索（最大5件）して Read。
- 既存パターン（test_kind、environment、MSW / QueryClient wrapper / 認証モックの要否、モックしている Next.js のモジュール、ヘルパの使い方）を `patterns` に記録。

---

## Phase 3: タスク分解 → JSON 確定書き込み（計画ルートのみ）

### 3-1. 分解（1サイクル=1テスト）
各サイクルが1つの `it` になるよう分解。`kind` に「テスト種別 + 正常系/異常系/境界」を記す。
- 典型: `lib` の純粋関数（正常 → 境界 → 不正入力）→ `api-client` / `hook`（取得成功 → API エラー）→ `component`（初期表示 → ユーザー操作 → ローディング → エラー表示 → 空状態）→ `server-action`（成功時の `revalidatePath` / `redirect` → 検証エラー）。

### 3-2. TaskCreate
タイトル `TDD: {task_title}`、各サイクルを1項目で作成。返却 ID を `todo_task_id` に記録。

### 3-2b. ユーザー指示（additional_instructions が None のときのみ）
追加指示の有無を確認（停止）。入力されれば `user_instructions` に保存、空なら空文字。

### 3-3. ワークフロー JSON の確定書き込み
`workflow-schema.md` の正準スキーマで `$TDD_ROOT/.claude/tdd-workflow/workflow-{workflow_id}.json` を Write（必須キー全部 + `status:"planning_done"` + `run_mode` + `current_cycle:1` + `completed_cycles:[]`）。
`settings_root` には Phase 0 で決めた `settings_root`（スクリプトの `root:`。リポジトリのルートからの相対で、ルートなら `"."`）を書く（必須キー）。
Write する前に、必須キーが揃い `cycle_plan` の長さが `total_cycles` と一致することを確かめる。欠けていれば計画完了としない。

### 3-4. 計画の承認（停止）
```
📋 計画完了 — {workflow_id}（{total_cycles} サイクル, run_mode={run_mode}）
[y] このまま Red へ / [a] 一気通貫（--auto）で進める / [e] 計画を修正 / [n] ここで終了（後で /tdd-nextjs:tdd {workflow_id} で再開）
```
ここで停止してユーザーの返答を待つ。`[y]` / `[a]` なら同じセッションのまま Phase 4 へ進む（計画時の分析や判断の経緯が文脈に残っているほうが Red の精度が上がるため、別セッションへの切り替えは勧めない）。`[a]` は `run_mode="auto"` を保存してから進む。`[e]` は指示を聞いて `cycle_plan` と `total_cycles` を直し、3-3 の検証（必須キー・`cycle_plan` の長さ == `total_cycles`）をやり直して JSON を Write し直す。TODO の項目も追加・削除・改題して同期してから、再度この承認を出す（後続の tdd-red は JSON と TODO から今サイクルの計画を読むため、文脈だけ直しても反映されない）。

> 注: 計画フェーズは JSON を Write するため Plan モードでは動かない（編集ブロック）。自動承認モードで実行すること。

---

## Phase 4: TDD サイクルループ（実行ルート）

`state-machine.md` の遷移表・モード・承認ゲートに従う。

### 4-1. 復元
同じセッションで計画から続けている場合、計画内容は文脈にあるので読み直さなくてよい。`/tdd-nextjs:tdd {workflow_id}` で再開した場合（別セッション・compact 後）は `workflow-{id}.json` を Read して必須キーを検証（`settings_root` が無い旧い JSON は、見つけた設定ルートの値とみなして失敗にせず、次に書くときに書き足す）する。`current_cycle` で次サイクル特定。`run_mode` 取得（引数で上書き指定があれば更新保存）。`todo_task_id` で TaskGet。未完了が無ければ Phase 5 へ。
再開したワークフローが `status:"planning_done"` のまま（`completed_cycles` が空）なら、計画が承認済みかを JSON からは判別できないので、Phase 4 に入る前に 3-4 の承認をもう一度出す。
再開時に `current-cycle.json` が残っていれば、サイクルの途中で中断している。Red からやり直さず、その `phase` の続きから 4-2 に入る（`red` → 承認ゲート①、`green` → Evac(plan)、`refactor` → Evac(review) → 承認ゲート②）。ただし `refactor` で、tdd-commit の「0. 中断からの再開判定」に当てはまる（コミットまで済んでいる）なら、Evac(review) と承認ゲート②は飛ばして tdd-commit から続ける（承認済みの内容はすでにコミットされている）。

### 4-2. サイクル実行（state-machine #2〜#8）
引数は `{workflow_id}`：
1. Red: `Skill(tdd-nextjs:tdd-red, "{workflow_id}")` → テスト追加・失敗確認・`current-cycle.json` 作成。→ 承認ゲート①（state-machine 準拠）。
2. Green: `Skill(tdd-nextjs:tdd-green, "{workflow_id}")` → 最小実装・pass。（自動）
3. Evac(plan): `Skill(tdd-nextjs:tdd-evacuator, "{workflow_id} --mode=plan")` → 提示のみ。（自動）
4. Refactor: `Skill(tdd-nextjs:tdd-refactor, "{workflow_id}")` → 品質改善・pass維持。（自動）
5. Evac(review): `Skill(tdd-nextjs:tdd-evacuator, "{workflow_id} --mode=review")` → 評価提示。→ 承認ゲート②。
6. Commit: `Skill(tdd-nextjs:tdd-commit, "{workflow_id}")` → コミット・`completed_cycles` 追記・`current-cycle.json` 削除。

### 4-3. Commit 検証ゲート（必須）
`git log -1 --format="%H"` が空でない / `completed_cycles` 末尾 `commit` が一致・`current_cycle`+1 / `current-cycle.json` 不在、を確認。失敗なら tdd-commit 再実行を指示し中断。

### 4-4. サイクル境界（停止 or 継続）
TaskUpdate で完了サイクルを `[x]`。`run_mode` に従う：
- `phase-stop`: まず `Skill(tdd-nextjs:tdd-evacuator, "{workflow_id} --mode=boundary")` で次サイクル以降の追加テスト提案を取得し、提案リストとともに停止して提示：
  ```
  ✅ Commit {sha} / 進捗 {current_cycle-1}/{total_cycles}

  📋 追加テスト提案（次サイクル以降）:
    1. {file}: {it の概要} — {理由}
    2. ...
  [Enter] 次サイクルへ / [+] 上記提案からテストを追加（サイクル挿入） / [a] ここから--auto / [q] 残りスキップして Coverage Review
  ```
  - `[+]`: 採用する提案（番号 or 自由入力）を聞き、`cycle_plan` 末尾に追加・`total_cycles`+1（JSON と TODO 両方更新）。
  - `[a]`: `run_mode="auto"` に更新して保存し、停止せず継続。 / `[q]`: Phase 5 へ。
- `auto`: 停止せず次サイクルの Red へ（サイクル境界の提案はスキップし、スコープは計画どおり維持。停止すべき条件に該当時は強制停止）。

### 4-5. ループ判定
未完了あり→4-2へ。全完了 or `[q]`→Phase 5へ。

---

## Phase 5: Coverage Review
`Skill(tdd-nextjs:tdd-coverage-review, "{workflow_id}")`。テスト種別×カテゴリの網羅性を分析し不足を追加・コミット、`coverage_review` 記録。（自動遷移。早期終了後こそ実行）

## Phase 5b: Optimize
`Skill(tdd-nextjs:tdd-optimize, "{workflow_id}")`（assess→analyze→plan→承認→execute→独立性検証）。

## Phase 6: 完了 + アーカイブ
- 完了サマリ表示。`status` を `"done"`、`updated_at` 更新。
- 任意: `status:"done"` の古い JSON を `$TDD_ROOT/.claude/tdd-workflow/archive/` へ移動。
- 次ステップ案内（push すれば CI がテスト実行。PR 作成）。

---

## エラーハンドリング
- Notion 取得失敗: 原因を提示し自由テキスト再起動を案内、中断。
- テスト種別の判定不能: 候補（どこに切り出してテストするか）を提示してユーザー選択を待つ（停止）。
- フェーズスキル失敗: `[r]再実行 / [s]保存して一時停止 / [q]Coverage Review へ`。状態は保存済みで再開可能。
- 状態 JSON 不整合: state-machine の停止条件に該当。修正方法を提示して中断。

全フェーズ完了/中断時に `updated_at` を更新し、ファイルから再開可能な状態を保つ。
