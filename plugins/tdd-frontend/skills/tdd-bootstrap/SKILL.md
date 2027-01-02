---
name: tdd-bootstrap
description: フロントエンド（Vue / Vite / Vitest）プロジェクトのスタック・パス・ツールを走査し、tdd-frontend 用の .claude/skills/_shared-tdd/ を生成する（承認制）。/tdd の初回起動時に自動で呼ばれるほか、「TDD の設定を作り直して」と頼まれたときに使う。
argument-hint: [--force]
model: opus
allowed-tools:
  - Bash(bash ${CLAUDE_PLUGIN_ROOT}/skills/tdd/scripts/find-settings-root.sh:*)
  - Bash(bash "${CLAUDE_PLUGIN_ROOT}/skills/tdd/scripts/find-settings-root.sh":*)
  - Read
  - Write
  - Glob
  - Grep
  - AskUserQuestion
  - Bash(ls:*)
  - Bash(find:*)
  - Bash(cat:*)
  - Bash(git check-ignore:*)
examples:
  - input: /tdd-bootstrap
    description: 初回セットアップ。プロジェクトを走査し、_shared-tdd/ を生成する。
  - input: /tdd-bootstrap --force
    description: 既に _shared-tdd/ がある場合でも再生成（上書き）する。
---

> `$TDD_ROOT` は設定ルート（`.claude/skills/_shared-tdd/` を置いたディレクトリ）の絶対パス。決め方と使い方は `${CLAUDE_PLUGIN_ROOT}/skills/tdd/references/settings-root.md`。引数にワークフロー ID があれば `bash "${CLAUDE_PLUGIN_ROOT}/skills/tdd/scripts/find-settings-root.sh" tdd-frontend --workflow <id>` で、無ければ `bash "${CLAUDE_PLUGIN_ROOT}/skills/tdd/scripts/find-settings-root.sh" tdd-frontend` で決める（`/tdd-frontend:tdd` の文脈には頼らない）。別のプラグインの設定（1 行目の `<!-- tdd-plugin: … -->` が違うもの）は読まない。コマンドと git は `cd "$TDD_ROOT" && …` で実行し、パスは `$TDD_ROOT` 起点で扱う（ファイル名を出す `git log` / `git diff` には `--relative`）。

フロントエンド（Vue/Vite 系）プロジェクトを走査し、`$TDD_ROOT/.claude/skills/_shared-tdd/` 配下に project-settings.md を含む 4 ファイルを生成する。`/tdd-frontend:tdd` の Phase 0 から自動呼び出しされるほか、単独でも実行できる。

## 引数

- `--force`: 既存の `$TDD_ROOT/.claude/skills/_shared-tdd/` を上書きする。未指定で既存ファイルがある場合は確認のうえ中断（または `[o]` で上書き）。

## Step 0: 置き場所（設定ルート `$TDD_ROOT`）を決める

`${CLAUDE_PLUGIN_ROOT}/skills/tdd/references/settings-root.md` を Read し、その「置き場所（bootstrap）」に従う。要点（手順は番号ではなく名前で指す）:

- `bash "${CLAUDE_PLUGIN_ROOT}/skills/tdd/scripts/find-settings-root.sh" tdd-frontend` を実行する。`root:` があれば、そこが既存の設定（上書き判定の対象）。`candidate:`（別の場所にあるこのプラグインの設定）は既存の設定として扱わず、上書きもしない
- 既定の置き場所はリポジトリのルート。ルートに別のプラグインの設定（`other: . (<名前>)`）か印の無い設定（`unmarked: .`）があれば、ルートには書かず、上書きもしない。印の無い設定は、その場で見出しと場所を見せて「このプラグインの設定か」を聞く（`/tdd-frontend:tdd` から答えが渡されていれば聞き直さない）。そうなら既存の設定として扱い（上書き判定の対象。`--force` なら上書きしてよい）、違うなら別のプラグインの設定として扱う。ルートに書かないときは、走査で見つけたこのスタックのディレクトリ（マニフェストのあるディレクトリ）を置き場所にする案を出し、承認ゲートで一緒に確かめる
- `candidate:` があるとき（同じプラグインを別のスタックでも使っている）は、走査で選んだこのスタックのマニフェストのディレクトリ（候補とは別のもの）を既定の置き場所にする。このスタック自体がルートにある（マニフェストがルートにあり、走査でもルートを選んだ）なら、ルートに置いてよい。そのときは承認ゲートで「設定の無いほかのスタックからも上へ辿ってこの設定が使われる（設定のあるスタックは、より近い自分の設定が先に選ばれる）」と添えて確かめる。このスタックのマニフェストがルート以外にあるのに置き場所がルートになってしまうとき（マニフェストの場所が決まらないときも含む）だけ、ルートには書かず、どのディレクトリに置くかを聞く（停止。ルート以外のスタックの設定をルートに置くと、別のスタックからも上へ辿ってその設定を黙って使い、候補も二度と出なくなる）
- スタックのディレクトリもルートで、ルートが別のプラグインに使われている（または印の無い設定がある）なら、何も書かずに止まる
- スタックのディレクトリ（置き場所の候補）は、作業ディレクトリではなくリポジトリ全体から決める: リポジトリのルートから `Glob **/`package.json`（`node_modules/` 除外。依存に `vue` / `vite` を持つもの）` で列挙し、1 つならそのディレクトリ（リポジトリ直下とは限らない）、複数なら候補を見せて選んでもらう（承認ゲートより前に聞いてよい）。置き場所を `$TDD_ROOT` に決めたら、Step 2 の走査（Glob・Read・コマンド）はすべて `$TDD_ROOT` を起点にする（Glob のパターンは `$TDD_ROOT/` を前に付け、コマンドは `cd "$TDD_ROOT" && …`）
- 置き場所が決まったら、書く前にその場所の `project-settings.md` をもう一度確かめ、あれば上書き判定をやり直す（別のプラグインの設定と、このプラグインのものだと確かめていない印の無い設定は `--force` でも上書きしない）
- 生成する `project-settings.md` の 1 行目は `<!-- tdd-plugin: tdd-frontend -->`（テンプレに入っている。消さない）。パスとテスト実行コマンドは `$TDD_ROOT` を起点に書く
- ワークフロー状態の ignore の確認は `cd "$TDD_ROOT" && git check-ignore -q .claude/tdd-workflow/`。追記先は、リポジトリのルートの `.gitignore`（`$TDD_ROOT` の `.gitignore` ではない）か、`git rev-parse --git-path info/exclude` が示すファイル。書く行は `{settings_root}/.claude/tdd-workflow/`（ルートなら `.claude/tdd-workflow/`）

以降の `$TDD_ROOT` はここで決めたディレクトリの絶対パス。

## Step 1: 上書き判定

`$TDD_ROOT/.claude/skills/_shared-tdd/project-settings.md` を Read：

- 存在しない → そのまま Step 2 へ
- 存在し、`--force` なし → 「既に存在します。再生成しますか？ [o]上書き / [n]中断」を確認（停止）
- 存在し、`--force` あり → そのまま Step 2 へ（上書き）

## Step 2: プロジェクト走査

以下を Glob / Grep / Bash(ls/find/cat) で確認し、検出結果を表にまとめる。

| 検出項目 | 確認方法 |
|---|---|
| アプリ名 | `package.json` の `name` / 無ければ `cat README*` の H1 / 最終的に cwd 名 |
| フレームワーク | `package.json` の deps で `vue` / `react` / `svelte` を判定（本 plugin は Vue 前提。React 等なら警告） |
| ビルド | `vite.config.*` の有無（Vite） |
| TypeScript | `tsconfig.json` + `.ts`/`.vue` 件数 |
| テストランナー | `package.json` で `vitest`（+ `vitest.config.*` / `vite.config` の test 設定） |
| コンポーネント検証 | `package.json` で `@testing-library/vue` / `@vue/test-utils` |
| user-event | `package.json` で `@testing-library/user-event` |
| API モック | `package.json` で `msw` + `Glob src/**/mocks/**` / `**/handlers*` |
| 状態管理 | `package.json` で `pinia` / `vuex` |
| spec 配置 | `Glob src/**/*.spec.{ts,js}` / `**/*.test.{ts,js}` で件数と配置（co-located か `__tests__` か）を判定 |
| factory | `Glob src/**/testUtils/**` / `**/factory*` |
| カバレッジ | `package.json` で `@vitest/coverage-v8` / `--coverage` scripts |
| lint | `package.json` で `eslint` + `.eslintrc*` / `eslint.config.*`、`prettier` |
| 型チェック | `package.json` scripts で `vue-tsc` / `tsc --noEmit` |
| パッケージマネージャ | `yarn.lock` → yarn / `pnpm-lock.yaml` → pnpm / `package-lock.json` → npm |
| husky / lint-staged | `package.json` を Grep（`husky` / `lint-staged`） + `.husky/` |
| CI | `Glob .circleci/config.yml .github/workflows/*.yml` |
| Notion 連携 | この plugin の挙動として常に「任意」を表示 |

検出結果を以下の形式で提示：

```
🔍 storefront のプロジェクト走査結果

| 項目 | 検出値 |
|---|---|
| アプリ名 | <name> |
| フレームワーク | Vue 3 / React / ... |
| ビルド | Vite / その他 |
| TypeScript | あり / なし |
| Vitest | あり (X spec files) |
| Testing Library | @testing-library/vue / @vue/test-utils / なし |
| MSW | あり / なし |
| 状態管理 | Pinia / Vuex / なし |
| spec 配置 | co-located *.spec.ts / __tests__ |
| カバレッジ | v8 / なし |
| lint | ESLint(+Prettier) / なし |
| パッケージマネージャ | yarn / pnpm / npm |
| husky/lint-staged | あり / なし |
| CI | GitHub Actions / CircleCI / なし |
```

## Step 3: 承認ゲート

```
↑ の内容で `$TDD_ROOT/.claude/skills/_shared-tdd/` を生成しますか？
[y] 生成 / [e] 個別編集 / [n] 中断
```

- `[y]` → Step 4 へ
- `[e]` → 「どの項目を変更しますか？」を聞き、自由入力で上書き。再度 `[y]/[e]/[n]` 確認。
- `[n]` → 中断（何も生成しない）

承認を得るまで Write しない（停止）。

## Step 4: ファイル生成

`$TDD_ROOT/.claude/skills/_shared-tdd/` ディレクトリを作成し、以下 4 ファイルを Write：

### 4-1. `project-settings.md`

下記テンプレを、Step 2 の検出結果で埋めて Write。「検出: なし」だった項目は対応行を削除するか「未導入」と明記する（推測で「あり」と書かない）。パッケージマネージャは検出値（`yarn`/`pnpm`/`npm run`）に統一する。

```markdown
<!-- tdd-plugin: tdd-frontend -->
# TDD スキル共通設定（Project Settings）— {app_name}

> 全 TDD スキルの単一情報源。各スキルは `Read $TDD_ROOT/.claude/skills/_shared-tdd/project-settings.md` で参照する。

## 構成とテスト

| | frontend |
|---|---|
| パッケージ | リポジトリ直下（{Vite 等} アプリ） |
| フレームワーク | {Vue 3 / React ...} + {TypeScript / JavaScript}。状態管理は {Pinia / Vuex / なし} |
| テスト | Vitest |
| コンポーネント検証 | {@testing-library/vue / @vue/test-utils} {+ user-event} |
| spec 配置 | {co-located `*.spec.ts` / `__tests__/`} |
| データ生成 | {factory あれば「ファクトリヘルパ（`<detected path>`）」/ なければ削除} |
| API モック | {MSW あれば「MSW（`<detected handlers path>`）」/ なければ「なし」} |
| カバレッジ | {v8 あれば「Vitest（v8）」/ なければ「未導入」} |

## テスト実行コマンド

frontend（{framework} / Vitest）（{pm} を使用）:
\`\`\`bash
{pm} test <file>                # 単一ファイル
{pm} test                       # 全件
{pm} test:ci  (または vitest run)  # 全件 1 回（CI 同様）
{coverage あれば: {pm} coverage}
{typecheck あれば: {pm} typecheck}
\`\`\`

## CI / hook

- {CI 検出結果: 「GitHub Actions がテストを走らせる」/ 「CircleCI がテストを走らせる」/ 「CI 未設定」}。
- {husky 検出時: 「pre-commit hook あり（husky + lint-staged）。`--no-verify` は使わない（→ `commit-convention.md`）」/ 無ければ削除}
- lint: {ESLint あれば「ESLint（+ Prettier）」/ なければ「未導入」}

## 不変条件（全スキル共通・破ってはいけない線）

1. 1サイクル = 1テスト = 1コミット。
2. TDD メタ情報をコード/spec に残さない。
3. テストの独立性を保つ（不変条件の中で最も優先する。崩れるとフレークや順序依存で Red/Green の信号そのものが信用できなくなる）: {MSW 検出時: MSW handler を各テストでリセット（`afterEach(resetHandlers)`）。} {Pinia 検出時: Pinia は各テストで新規（`setActivePinia(createPinia())`）。} グローバル状態をテスト間で共有しない。
4. Testing Library の作法: 要素はロール/アクセシブルネームで取得（`getByRole`/`findByRole` 優先）、実装詳細に依存しない。`data-testid` は最後の手段。操作は user-event。
5. {MSW 検出時: API 連携は MSW でモック（正常系は共通 handler、異常系は各テストで `server.use(...)` 上書き）。実通信はしない。}
6. Green は最小実装のみ（YAGNI）。
7. 承認ゲートは Red 完了後と Commit 直前の2箇所。
8. ターン粒度: 既定は各フェーズで停止。一気通貫は `--auto` でのみ。→ `state-machine.md` 参照。

## ブランチ / コミット

- main: `main`。feature: `feature/{description}`。
- コミット規約・署名は `commit-convention.md` 参照。
- Notion 統合はオプション（`tdd/SKILL.md` の Phase 1a 参照）。
```

### 4-2. `commit-convention.md` / `workflow-schema.md` / `state-machine.md`

plugin 同梱のテンプレ（`${CLAUDE_PLUGIN_ROOT}/skills/_shared-tdd/{filename}`）を Read して Write する（プロジェクト固有差分は project-settings.md に集約）。ただし 3 ファイルの見出しのリポ名（`— storefront`）は実プロジェクト名に置換し、`commit-convention.md` の「pre-commit hook あり（husky + lint-staged）」の段落は検出結果に合わせる（hook 無しなら「hook が無いため、コミット前に lint を手動実行する」に書き換える）。`${CLAUDE_PLUGIN_ROOT}` が解決できない環境では、`plugins/tdd-frontend/skills/_shared-tdd/{filename}` を相対 Read する。

## Step 5: ワークフロー状態の git 追跡設定（確認）

`/tdd-frontend:tdd` は実行中に `$TDD_ROOT/.claude/tdd-workflow/` へ状態ファイルを書き出す（`workflow-{id}.json` / `current-cycle.json` / `notion-context-*.json` / `optimization-report-*.md`）。これらは開発者ごとの進行中の作業状態であり、コミットするとレビューのノイズや複数人作業時のコンフリクトの原因になる。Notion 連携を使う場合はタスク本文のキャッシュも含まれる。

### 5-1. 現状確認
```bash
cd "$TDD_ROOT" && git check-ignore -q .claude/tdd-workflow/
```
終了コードで判定する（`echo` を繋がない。128 を「未無視」と誤認しないため）:
- 0（既に無視されている） → 何もせず次へ（サマリで「設定済み」と報告）。
- 1（無視されていない） → 5-2 へ。
- 128（git 管理下でない） → このステップをスキップ。

### 5-2. ユーザーに確認（AskUserQuestion・必須）
「TDD ワークフローの状態ファイルを git 管理から除外しますか？」として次を提示する:

- `.gitignore` に追加（推奨） — チーム全員に効く。`.gitignore` の変更自体はコミット対象になる。
- `.git/info/exclude` に追加 — このクローンのみ。`.gitignore` を変更したくない場合に。他メンバーには効かない。
- 除外しない — ワークフローの計画・進捗をチームで共有・レビューしたい場合。

### 5-3. 適用（承認された選択のみ）
対象ファイル（リポジトリのルートの `.gitignore`、または `git rev-parse --git-path info/exclude` が示すファイル。`$TDD_ROOT` が `frontend` などでも、`$TDD_ROOT` の下の `.gitignore` や `.git/info/exclude` には書かない。書く行は `{settings_root}/` 付きなので、ルートの `.gitignore` でなければ効かない）を Read し、同じ行が既にあれば何もしない。無ければ末尾に追記して Write する:

```
# TDD ワークフローの進行状態（開発者ごとの一時ファイル）
{settings_root}/.claude/tdd-workflow/
```

`{settings_root}` は `settings_root`（例: `frontend`）。ルートなら `.claude/tdd-workflow/` とだけ書く（先頭に `./` を付けない。付けると何も無視されない）。

追記後に `cd "$TDD_ROOT" && git check-ignore -q .claude/tdd-workflow/` を再実行し、実際に効いていることを確認する。効いていなければ原因（別の否定パターン等）を提示する。

> ⚠️ `$TDD_ROOT/.claude/skills/_shared-tdd/` はチームで共有すべき設定なので ignore しない。このステップの対象は `$TDD_ROOT/.claude/tdd-workflow/` のみ。

## Step 6: サマリ提示

```
✅ Bootstrap 完了 — `$TDD_ROOT/.claude/skills/_shared-tdd/`
- project-settings.md  (走査結果から生成)
- commit-convention.md (テンプレからコピー)
- workflow-schema.md   (テンプレからコピー)
- state-machine.md     (テンプレからコピー)

次のステップ:
1. project-settings.md を開いて検出に漏れた項目を補完
2. /tdd-frontend:tdd "<タスク>" で TDD ワークフロー開始
```

> サマリにはワークフロー状態の git 追跡設定の結果（`.gitignore` に追加 / `.git/info/exclude` に追加 / 除外しない / 既に設定済み）を 1 行含める。

## エラーハンドリング

- `package.json` が存在しない → 「ここは JS/TS フロントエンドプロジェクトではないようです。中断します」と提示して終了。あわせて汎用版 `tdd-universal` plugin（任意の言語向け。対話型 bootstrap でスタックを聞き取って設定を構築）の利用を案内する。
- Vue 以外（React/Svelte）を検出 → 「この plugin は Vue + Vitest 前提です。テストランナーが Vitest なら概ね流用できますが、コンポーネント検証の記述は手動調整が必要です」と警告のうえ続行可否を確認。
- テストランナーが Vitest でない（Jest 等）→ 警告のみ出し、テスト実行コマンドを検出値で埋めて生成（ユーザーが手動で調整する前提）。
- 既存 `$TDD_ROOT/.claude/skills/_shared-tdd/` がある状態で `--force` 未指定 → 承認なしに上書きしない。
