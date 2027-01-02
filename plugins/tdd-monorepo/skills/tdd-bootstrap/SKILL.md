---
name: tdd-bootstrap
description: モノレポの backend（Rails）と frontend（Vue + Vite）のパッケージ・パス・ツールを走査し、tdd-monorepo 用の .claude/skills/_shared-tdd/ を生成する（承認制）。/tdd の初回起動時に自動で呼ばれるほか、「TDD の設定を作り直して」と頼まれたときに使う。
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
    description: 初回セットアップ。モノレポを走査し、_shared-tdd/ を生成する。
  - input: /tdd-bootstrap --force
    description: 既に _shared-tdd/ がある場合でも再生成（上書き）する。
---

> `$TDD_ROOT` は設定ルート（`.claude/skills/_shared-tdd/` を置いたディレクトリ）の絶対パス。決め方と使い方は `${CLAUDE_PLUGIN_ROOT}/skills/tdd/references/settings-root.md`。引数にワークフロー ID があれば `bash "${CLAUDE_PLUGIN_ROOT}/skills/tdd/scripts/find-settings-root.sh" tdd-monorepo --workflow <id>` で、無ければ `bash "${CLAUDE_PLUGIN_ROOT}/skills/tdd/scripts/find-settings-root.sh" tdd-monorepo` で決める（`/tdd-monorepo:tdd` の文脈には頼らない）。別のプラグインの設定（1 行目の `<!-- tdd-plugin: … -->` が違うもの）は読まない。コマンドと git は `cd "$TDD_ROOT" && …` で実行し、パスは `$TDD_ROOT` 起点で扱う（ファイル名を出す `git log` / `git diff` には `--relative`）。

モノレポ（Rails backend + Vue frontend）を走査し、`$TDD_ROOT/.claude/skills/_shared-tdd/` 配下に project-settings.md を含む 4 ファイルを生成する。`/tdd-monorepo:tdd` の Phase 0 から自動呼び出しされるほか、単独でも実行できる。

## 引数

- `--force`: 既存の `$TDD_ROOT/.claude/skills/_shared-tdd/` を上書きする。未指定で既存ファイルがある場合は確認のうえ中断（または `[o]` で上書き）。

## Step 0: 置き場所（設定ルート `$TDD_ROOT`）を決める

`${CLAUDE_PLUGIN_ROOT}/skills/tdd/references/settings-root.md` を Read し、その「置き場所（bootstrap）」に従う。要点（手順は番号ではなく名前で指す）:

- `bash "${CLAUDE_PLUGIN_ROOT}/skills/tdd/scripts/find-settings-root.sh" tdd-monorepo` を実行する。`root:` があれば、そこが既存の設定（上書き判定の対象）。`candidate:`（別の場所にあるこのプラグインの設定）は既存の設定として扱わず、上書きもしない
- tdd-monorepo の置き場所はリポジトリのルートに限る（1 つの設定で backend と frontend を扱うため、片方のディレクトリには置かない）。`candidate:`（別の場所にある tdd-monorepo の設定）があってもルートに置く（承認ゲートで、候補の設定は別物として残ることを添える）。ルートに別のプラグインの設定（`other: . (<名前>)`）か印の無い設定（`unmarked: .`）があれば、何も書かずに止まり、「別のプラグインの設定をそのスタックのディレクトリに移してから実行してください」と伝える。印の無い設定は、その場で見出しと場所を見せて「このプラグインの設定か」を聞き（`/tdd-monorepo:tdd` から答えが渡されていれば聞き直さない）、そうなら既存の設定として扱う（上書き判定の対象。`--force` なら上書きしてよい）
- 置き場所が決まったら、書く前にその場所の `project-settings.md` をもう一度確かめ、あれば上書き判定をやり直す（別のプラグインの設定と、このプラグインのものだと確かめていない印の無い設定は `--force` でも上書きしない）
- 生成する `project-settings.md` の 1 行目は `<!-- tdd-plugin: tdd-monorepo -->`（テンプレに入っている。消さない）。パスとテスト実行コマンドは `$TDD_ROOT` を起点に書く
- ワークフロー状態の ignore の確認は `cd "$TDD_ROOT" && git check-ignore -q .claude/tdd-workflow/`。追記先は、リポジトリのルートの `.gitignore`（`$TDD_ROOT` の `.gitignore` ではない）か、`git rev-parse --git-path info/exclude` が示すファイル。書く行は `{settings_root}/.claude/tdd-workflow/`（ルートなら `.claude/tdd-workflow/`）

以降の `$TDD_ROOT` はここで決めたディレクトリの絶対パス。

## Step 1: 上書き判定

`$TDD_ROOT/.claude/skills/_shared-tdd/project-settings.md` を Read：

- 存在しない → そのまま Step 2 へ
- 存在し、`--force` なし → 「既に存在します。再生成しますか？ [o]上書き / [n]中断」を確認（停止）
- 存在し、`--force` あり → そのまま Step 2 へ（上書き）

## Step 2: モノレポ走査

### 2-1. パッケージディレクトリの特定（最初にやる）
モノレポは backend / frontend が別ディレクトリに分かれる。まず両者の場所を突き止める。

| 対象 | 確認方法 |
|---|---|
| backend パッケージ | `Glob **/Gemfile`（`node_modules`/`vendor` 除く）→ `Gemfile` があり `gem ['"]rails['"]` を含むディレクトリ（例 `api/`, `server/`, `backend/`） |
| frontend パッケージ | `Glob **/package.json`（`node_modules` 除く）→ deps に `vue`（または `react`）を含み `vite.config.*` があるディレクトリ（例 `web/`, `client/`, `frontend/`） |

- 両方見つかる → モノレポとして続行。
- 片方しか無い → 「これは単一スタックのようです。`tdd-rails` / `tdd-frontend` の単体プラグインの方が適切かもしれません」と伝え、続行可否を確認（片方だけのエコシステムで生成することは可能）。

### 2-2. 各パッケージのツール検出
特定したパッケージ配下で以下を検出する。

backend（`{be}/`）:

| 検出項目 | 確認方法 |
|---|---|
| アプリ名 | `{be}/config/application.rb` の `module` |
| RSpec | `{be}/Gemfile` の `rspec-rails` + `Glob {be}/spec/**/*_spec.rb` |
| spec サブディレクトリ | `Glob {be}/spec/*/` |
| FactoryBot / WebMock / Committee / Pundit / Bullet / SimpleCov / Rubocop | `{be}/Gemfile` を Grep |
| マルチテナント | `{be}/Gemfile` の `acts_as_tenant` OR Grep `ApplicationRecord.client` |

frontend（`{fe}/`）:

| 検出項目 | 確認方法 |
|---|---|
| フレームワーク | `{fe}/package.json` deps（`vue` / `react`） |
| Vitest / Testing Library / user-event / MSW / Pinia / coverage-v8 / ESLint | `{fe}/package.json` を Grep |
| spec 配置 | `Glob {fe}/src/**/*.spec.{ts,js}`（co-located か `__tests__` か） |
| factory | `Glob {fe}/src/**/testUtils/**` / `**/factory*` |
| パッケージマネージャ | `{fe}/yarn.lock`→yarn / `pnpm-lock.yaml`→pnpm / `package-lock.json`→npm |

共通: husky/lint-staged（ルート or 各パッケージの `package.json` + `.husky/`）、CI（`Glob .circleci/config.yml .github/workflows/*.yml`）、Notion 連携は常に「任意」。

検出結果を表で提示（backend パッケージ名・frontend パッケージ名・各ツールの有無・パッケージマネージャ）。

## Step 3: 承認ゲート

```
↑ の内容で `$TDD_ROOT/.claude/skills/_shared-tdd/` を生成しますか？
[y] 生成 / [e] 個別編集 / [n] 中断
```

- `[y]` → Step 4 へ / `[e]` → 変更項目を聞き自由入力で上書き、再確認 / `[n]` → 中断（何も生成しない）

承認を得るまで Write しない（停止）。

## Step 4: ファイル生成

`$TDD_ROOT/.claude/skills/_shared-tdd/` を作成し、以下 4 ファイルを Write：

### 4-1. `project-settings.md`
plugin 同梱テンプレ（`${CLAUDE_PLUGIN_ROOT}/skills/_shared-tdd/project-settings.md`）を土台に、検出結果で以下を置換して Write：
- 見出しのリポ名を実プロジェクト名に。
- 2つのエコシステム表のパッケージパス（`api/`→検出した `{be}/`、`web/`→検出した `{fe}/`）・各ツール（検出「なし」の行は削除 or 「未導入」と明記。推測で「あり」と書かない）。
- テスト実行コマンドの `cd {be}` / `cd {fe}` を実パスに、パッケージマネージャを検出値（yarn/pnpm/npm run）に。
- 不変条件: マルチテナント未検出なら backend の該当行を一般化、Committee 未検出なら OpenAPI 契約の行を削除、MSW 未検出なら frontend の該当行を調整。
- 片方のエコシステムのみのプロジェクトなら、もう一方の列・記述を削除する。

### 4-2. `commit-convention.md` / `workflow-schema.md` / `state-machine.md`
plugin 同梱のテンプレ（`${CLAUDE_PLUGIN_ROOT}/skills/_shared-tdd/{filename}`）を Read して Write する（プロジェクト固有の差分は project-settings.md に集約。パッケージパスの実値が必要なら state-machine.md の lint コマンド例だけ置換）。ただし 3 ファイルの見出しのリポ名（`— retail-hub`）は実プロジェクト名に置換し、`commit-convention.md` の「pre-commit hook あり（husky + lint-staged）」の段落は検出結果に合わせる（hook 無しなら「hook が無いため、コミット前に lint を手動実行する」に書き換える）。`${CLAUDE_PLUGIN_ROOT}` が解決できない環境では `plugins/tdd-monorepo/skills/_shared-tdd/{filename}` を相対 Read する。

## Step 5: ワークフロー状態の git 追跡設定（確認）

`/tdd-monorepo:tdd` は実行中に `$TDD_ROOT/.claude/tdd-workflow/` へ状態ファイルを書き出す（`workflow-{id}.json` / `current-cycle.json` / `notion-context-*.json` / `optimization-report-*.md`）。これらは開発者ごとの進行中の作業状態であり、コミットするとレビューのノイズや複数人作業時のコンフリクトの原因になる。Notion 連携を使う場合はタスク本文のキャッシュも含まれる。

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
✅ Bootstrap 完了 — `$TDD_ROOT/.claude/skills/_shared-tdd/`（backend={be}/ , frontend={fe}/）
- project-settings.md  (走査結果から生成)
- commit-convention.md / workflow-schema.md / state-machine.md (テンプレからコピー)

次のステップ:
1. project-settings.md を開いて検出に漏れた項目を補完
2. /tdd-monorepo:tdd "<タスク>" で TDD ワークフロー開始（backend/frontend は自動判定）
```

> サマリにはワークフロー状態の git 追跡設定の結果（`.gitignore` に追加 / `.git/info/exclude` に追加 / 除外しない / 既に設定済み）を 1 行含める。

## エラーハンドリング

- backend も frontend も見つからない → 「モノレポの backend(Rails)/frontend(Vue) を特定できませんでした。中断します」と提示して終了。あわせて汎用版 `tdd-universal` plugin（任意の言語・構成向け。対話型 bootstrap でスタックを聞き取って設定を構築）の利用を案内する。
- backend または frontend しか無い → 単体プラグイン（`tdd-rails` / `tdd-frontend`）の利用を案内しつつ、希望あれば片側のみで生成。
- 既存 `$TDD_ROOT/.claude/skills/_shared-tdd/` がある状態で `--force` 未指定 → 承認なしに上書きしない。
