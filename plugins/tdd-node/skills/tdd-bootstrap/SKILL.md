---
name: tdd-bootstrap
description: TypeScript + Node.js バックエンドのスタック・レイヤー構成・テストランナー・ツールを走査し、tdd-node 用の .claude/skills/_shared-tdd/ を生成する（承認制）。/tdd の初回起動時に自動で呼ばれるほか、「TDD の設定を作り直して」と頼まれたときに使う。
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

> `$TDD_ROOT` は設定ルート（`.claude/skills/_shared-tdd/` を置いたディレクトリ）の絶対パス。決め方と使い方は `${CLAUDE_PLUGIN_ROOT}/skills/tdd/references/settings-root.md`。引数にワークフロー ID があれば `bash "${CLAUDE_PLUGIN_ROOT}/skills/tdd/scripts/find-settings-root.sh" tdd-node --workflow <id>` で、無ければ `bash "${CLAUDE_PLUGIN_ROOT}/skills/tdd/scripts/find-settings-root.sh" tdd-node` で決める（`/tdd-node:tdd` の文脈には頼らない）。別のプラグインの設定（1 行目の `<!-- tdd-plugin: … -->` が違うもの）は読まない。コマンドと git は `cd "$TDD_ROOT" && …` で実行し、パスは `$TDD_ROOT` 起点で扱う（ファイル名を出す `git log` / `git diff` には `--relative`）。

TypeScript / Node.js バックエンドプロジェクトを走査し、`$TDD_ROOT/.claude/skills/_shared-tdd/` 配下に project-settings.md を含む 4 ファイルを生成する。`/tdd-node:tdd` の Phase 0 から自動呼び出しされるほか、単独でも実行できる。

## 引数

- `--force`: 既存の `$TDD_ROOT/.claude/skills/_shared-tdd/` を上書きする。未指定で既存ファイルがある場合は確認のうえ中断（または `[o]` で上書き）。

## Step 0: 置き場所（設定ルート `$TDD_ROOT`）を決める

`${CLAUDE_PLUGIN_ROOT}/skills/tdd/references/settings-root.md` を Read し、その「置き場所（bootstrap）」に従う。要点（手順は番号ではなく名前で指す）:

- `bash "${CLAUDE_PLUGIN_ROOT}/skills/tdd/scripts/find-settings-root.sh" tdd-node` を実行する。`root:` があれば、そこが既存の設定（上書き判定の対象）。`candidate:`（別の場所にあるこのプラグインの設定）は既存の設定として扱わず、上書きもしない
- 既定の置き場所はリポジトリのルート。ルートに別のプラグインの設定（`other: . (<名前>)`）か印の無い設定（`unmarked: .`）があれば、ルートには書かず、上書きもしない。印の無い設定は、その場で見出しと場所を見せて「このプラグインの設定か」を聞く（`/tdd-node:tdd` から答えが渡されていれば聞き直さない）。そうなら既存の設定として扱い（上書き判定の対象。`--force` なら上書きしてよい）、違うなら別のプラグインの設定として扱う。ルートに書かないときは、走査で見つけたこのスタックのディレクトリ（マニフェストのあるディレクトリ）を置き場所にする案を出し、承認ゲートで一緒に確かめる
- `candidate:` があるとき（同じプラグインを別のスタックでも使っている）は、走査で選んだこのスタックのマニフェストのディレクトリ（候補とは別のもの）を既定の置き場所にする。このスタック自体がルートにある（マニフェストがルートにあり、走査でもルートを選んだ）なら、ルートに置いてよい。そのときは承認ゲートで「設定の無いほかのスタックからも上へ辿ってこの設定が使われる（設定のあるスタックは、より近い自分の設定が先に選ばれる）」と添えて確かめる。このスタックのマニフェストがルート以外にあるのに置き場所がルートになってしまうとき（マニフェストの場所が決まらないときも含む）だけ、ルートには書かず、どのディレクトリに置くかを聞く（停止。ルート以外のスタックの設定をルートに置くと、別のスタックからも上へ辿ってその設定を黙って使い、候補も二度と出なくなる）
- スタックのディレクトリもルートで、ルートが別のプラグインに使われている（または印の無い設定がある）なら、何も書かずに止まる
- スタックのディレクトリ（置き場所の候補）は、作業ディレクトリではなくリポジトリ全体から決める: リポジトリのルートから `Glob **/`package.json`（`node_modules/` 除外。Node のバックエンドらしいもの）` で列挙し、1 つならそのディレクトリ（リポジトリ直下とは限らない）、複数なら候補を見せて選んでもらう（承認ゲートより前に聞いてよい）。置き場所を `$TDD_ROOT` に決めたら、Step 2 の走査（Glob・Read・コマンド）はすべて `$TDD_ROOT` を起点にする（Glob のパターンは `$TDD_ROOT/` を前に付け、コマンドは `cd "$TDD_ROOT" && …`）
- 置き場所が決まったら、書く前にその場所の `project-settings.md` をもう一度確かめ、あれば上書き判定をやり直す（別のプラグインの設定と、このプラグインのものだと確かめていない印の無い設定は `--force` でも上書きしない）
- 生成する `project-settings.md` の 1 行目は `<!-- tdd-plugin: tdd-node -->`（テンプレに入っている。消さない）。パスとテスト実行コマンドは `$TDD_ROOT` を起点に書く
- ワークフロー状態の ignore の確認は `cd "$TDD_ROOT" && git check-ignore -q .claude/tdd-workflow/`。追記先は、リポジトリのルートの `.gitignore`（`$TDD_ROOT` の `.gitignore` ではない）か、`git rev-parse --git-path info/exclude` が示すファイル。書く行は `{settings_root}/.claude/tdd-workflow/`（ルートなら `.claude/tdd-workflow/`）

以降の `$TDD_ROOT` はここで決めたディレクトリの絶対パス。

## Step 1: 上書き判定

`$TDD_ROOT/.claude/skills/_shared-tdd/project-settings.md` を Read：

- 存在しない → そのまま Step 2 へ
- 存在し、`--force` なし → 「既に存在します。再生成しますか？ [o]上書き / [n]中断」を確認（停止）。部分修正だけなら `/tdd-node:tdd-project-settings-update` が適切と併せて案内。
- 存在し、`--force` あり → そのまま Step 2 へ（上書き）

## Step 2: プロジェクト走査

### 2-1. 対象パッケージの特定（モノレポ対応・最初にやる）
`Glob **/package.json`（`node_modules` 除外）で候補を列挙する。
- 1つだけ → そのディレクトリが対象（リポジトリ直下とは限らない。`api/package.json` だけの構成もある）。Step 0 で決めた `$TDD_ROOT` と同じはず。
- 複数（workspaces / turborepo / nx）→ ルートの `package.json` の `workspaces`、`pnpm-workspace.yaml`、`turbo.json`、`nx.json` を確認。どのパッケージを TDD の対象にするかは Step 3 でユーザーに選ばせる（バックエンドらしい候補＝`express`/`fastify`/`hono`/`@nestjs/core` を依存に持つものを第一候補として提示）。

### 2-2. スタック検出（対象パッケージ配下）

| 検出項目 | 確認方法 |
|---|---|
| プロジェクト名 | `package.json` の `name` |
| TypeScript | `tsconfig.json` + `typescript` 依存。ESM/CJS は `"type"` と `tsconfig` の `module` で判定 |
| テストランナー | 依存に `vitest` / `jest` / `mocha`。設定ファイル `vitest.config.*` / `jest.config.*` |
| Web フレームワーク | 依存に `express` / `fastify` / `hono` / `@nestjs/core` |
| HTTP テスト | 依存に `supertest` / `light-my-request`（Fastify inject）/ NestJS の `@nestjs/testing` |
| ORM / DB | `prisma` / `drizzle-orm` / `typeorm` / `knex` / `mongoose` + マイグレーションディレクトリ |
| スキーマ検証 | `zod` / `valibot` / `yup` / `class-validator` |
| 外部 API モック | `msw` / `nock` |
| テスト配置 | `Glob **/*.{test,spec}.ts` で件数と配置（co-located / `tests/` / `__tests__/`）を判定 |
| ファクトリ | `Glob **/testUtils/**` / `**/factories/**` / `@faker-js/faker` |
| lint / format | `.eslintrc*` / `eslint.config.*` / `prettier` |
| 型チェック | `scripts` の `typecheck` / `tsc --noEmit` |
| パッケージマネージャ | `yarn.lock` → yarn / `pnpm-lock.yaml` → pnpm / `package-lock.json` → npm |
| husky / lint-staged | `package.json` を Grep + `.husky/` / `lefthook.yml` |
| CI | `.github/workflows/*.yml` / `.circleci/config.yml` |

### 2-3. 実コマンドの抽出（最優先）
`package.json` の `scripts` に実際のコマンドがあればそれを最優先で採用する（`test` / `test:unit` / `typecheck` / `lint` / `coverage`）。推測より実物。

### 2-4. レイヤー構成の抽出
`src/` 配下のディレクトリを列挙し、実際の層の名前を把握する（`routes` / `controllers` / `handlers` / `services` / `usecases` / `repositories` / `models` / `schemas` など）。テンプレの `routes/services/repositories` を押し付けず、実態の名前を使う。

### 2-5. 独立性の担保方法の抽出
既存テストのセットアップを 1〜2 件 Read し、実際にどう独立性を保っているか観察する（トランザクションロールバック / truncate / testcontainers / インメモリ DB / `vi.restoreAllMocks` / `server.resetHandlers`）。

### 2-6. 検出結果の提示
```
🔍 プロジェクト走査結果

| 項目 | 検出値 |
|---|---|
| プロジェクト名 | <name> |
| 対象パッケージ | <path>（モノレポなら選択結果） |
| TypeScript | あり（ESM/CJS） |
| テストランナー | Vitest / Jest / なし |
| Web フレームワーク | Express / Fastify / Hono / NestJS / なし |
| HTTP テスト | supertest / inject / なし |
| ORM / DB | Prisma / Drizzle / ... / なし |
| スキーマ検証 | Zod / ... / なし |
| 外部 API モック | MSW / nock / なし |
| テスト配置 | co-located *.test.ts（X 件） |
| レイヤー構成 | <実際のディレクトリ名> |
| 独立性の担保 | <既存テストから抽出 / 不明> |
| lint / 型 | <cmd> / 未導入 |
| パッケージマネージャ | yarn / pnpm / npm |
| husky/lint-staged | あり / なし |
| CI | GitHub Actions / CircleCI / なし |

❓ 未確定の項目: <列挙>
```

## Step 3: 対話ヒアリング（未確定項目のみ）

未確定・推定の項目だけ AskUserQuestion で聞く（1回最大4問。多ければ優先度順に分割）。

- 対象パッケージ（モノレポ検出時）: 候補を選択肢に。
- テストランナーが Jest だった場合: 単一ケース実行を `jest {path} -t "{case}"`、ランダム順序を `--randomize` に読み替えて確定する（テンプレは Vitest 前提なのでコマンド節を全面的に書き換える）。
- 独立性の担保方法（既存テストから抽出できなかった場合）: 「トランザクションロールバック」「各ケースで truncate」「testcontainers」「DB を使わない（モックのみ）」「その他」から選択（複数可）。
- レイヤー構成の呼び方（`src/` の構成が想定と違う場合）: 実際の層名と依存方向を確認。
- プロジェクト固有の追加不変条件（任意）。

> 推測で埋めない。分からない項目は「未導入」「未対応」と明記する。

## Step 4: 承認ゲート

```
↑ の内容で `$TDD_ROOT/.claude/skills/_shared-tdd/` を生成しますか？
[y] 生成 / [e] 個別編集 / [n] 中断
```
- `[y]` → Step 5 へ / `[e]` → 変更項目を聞き自由入力で上書き、再確認 / `[n]` → 中断（何も生成しない）

承認を得るまで Write しない（停止）。

## Step 5: ファイル生成

`$TDD_ROOT/.claude/skills/_shared-tdd/` を作成し、以下 4 ファイルを Write：

### 5-1. `project-settings.md`
plugin 同梱テンプレ（`${CLAUDE_PLUGIN_ROOT}/skills/_shared-tdd/project-settings.md`）を Read し、検出＋ヒアリング結果で置換して Write：
- 見出しのリポ名を実プロジェクト名に。
- 構成とテストの表を検出値に（検出「なし」の行は削除 or 「未導入」と明記。推測で「あり」と書かない）。
- レイヤー構成を実際のディレクトリ名に置換（Step 2-4 の結果）。
- テスト実行コマンドをパッケージマネージャと実 scripts に合わせる。モノレポで、設定ルート（`$TDD_ROOT`）と対象パッケージのディレクトリが違うときだけ `cd {package_root} && ...`（`package_root` は `$TDD_ROOT` からの相対）を付ける。`$TDD_ROOT` が対象パッケージなら付けない。Jest なら Vitest 用コマンドを全面差し替え。
- 不変条件: DB を使わないなら 3 のロールバック記述を調整、Zod 未導入なら 5 を実際のスキーマ検証手段に置換（無ければ削除）、レイヤー名は 6 を実態に合わせる。

### 5-2. `commit-convention.md` / `workflow-schema.md` / `state-machine.md`
plugin 同梱のテンプレ（`${CLAUDE_PLUGIN_ROOT}/skills/_shared-tdd/{filename}`）を Read して Write する（プロジェクト固有差分は project-settings.md に集約）。ただし 3 ファイルの見出しのリポ名（`— order-api`）は実プロジェクト名に置換し、`commit-convention.md` の「pre-commit hook あり（husky + lint-staged）」の段落は検出結果に合わせる（hook 無しなら「hook が無いため、コミット前に lint / typecheck を手動実行する」に書き換える）。`${CLAUDE_PLUGIN_ROOT}` が解決できない環境では `plugins/tdd-node/skills/_shared-tdd/{filename}` を相対 Read する。

### 5-3. 生成内容の検証
生成した `project-settings.md` を Read し直し、テスト実行コマンドが実在するか（`package.json` の `scripts` と整合するか）を確認する。

## Step 6: ワークフロー状態の git 追跡設定（確認）

`/tdd-node:tdd` は実行中に `$TDD_ROOT/.claude/tdd-workflow/` へ状態ファイルを書き出す（`workflow-{id}.json` / `current-cycle.json` / `notion-context-*.json` / `optimization-report-*.md`）。これらは開発者ごとの進行中の作業状態であり、コミットするとレビューのノイズや複数人作業時のコンフリクトの原因になる。Notion 連携を使う場合はタスク本文のキャッシュも含まれる。

### 6-1. 現状確認
```bash
cd "$TDD_ROOT" && git check-ignore -q .claude/tdd-workflow/
```
終了コードで判定する（`echo` を繋がない。128 を「未無視」と誤認しないため）:
- 0（既に無視されている） → 何もせず次へ（サマリで「設定済み」と報告）。
- 1（無視されていない） → 6-2 へ。
- 128（git 管理下でない） → このステップをスキップ。

### 6-2. ユーザーに確認（AskUserQuestion・必須）
「TDD ワークフローの状態ファイルを git 管理から除外しますか？」として次を提示する:

- `.gitignore` に追加（推奨） — チーム全員に効く。`.gitignore` の変更自体はコミット対象になる。
- `.git/info/exclude` に追加 — このクローンのみ。`.gitignore` を変更したくない場合に。他メンバーには効かない。
- 除外しない — ワークフローの計画・進捗をチームで共有・レビューしたい場合。

### 6-3. 適用（承認された選択のみ）
対象ファイル（リポジトリのルートの `.gitignore`、または `git rev-parse --git-path info/exclude` が示すファイル。`$TDD_ROOT` が `frontend` などでも、`$TDD_ROOT` の下の `.gitignore` や `.git/info/exclude` には書かない。書く行は `{settings_root}/` 付きなので、ルートの `.gitignore` でなければ効かない）を Read し、同じ行が既にあれば何もしない。無ければ末尾に追記して Write する:

```
# TDD ワークフローの進行状態（開発者ごとの一時ファイル）
{settings_root}/.claude/tdd-workflow/
```

`{settings_root}` は `settings_root`（例: `frontend`）。ルートなら `.claude/tdd-workflow/` とだけ書く（先頭に `./` を付けない。付けると何も無視されない）。

追記後に `cd "$TDD_ROOT" && git check-ignore -q .claude/tdd-workflow/` を再実行し、実際に効いていることを確認する。効いていなければ原因（別の否定パターン等）を提示する。

> ⚠️ `$TDD_ROOT/.claude/skills/_shared-tdd/` はチームで共有すべき設定なので ignore しない。このステップの対象は `$TDD_ROOT/.claude/tdd-workflow/` のみ。

## Step 7: サマリ提示

```
✅ Bootstrap 完了 — `$TDD_ROOT/.claude/skills/_shared-tdd/`
対象: {package_root} / ランナー: {runner} / レイヤー: {layers}

- project-settings.md  (走査 + ヒアリングから生成)
- commit-convention.md / workflow-schema.md / state-machine.md (テンプレからコピー)

次のステップ:
1. project-settings.md を確認（特にテスト実行コマンドとレイヤー構成）
2. /tdd-node:tdd "<タスク>" で TDD ワークフロー開始
```

> サマリにはワークフロー状態の git 追跡設定の結果（`.gitignore` に追加 / `.git/info/exclude` に追加 / 除外しない / 既に設定済み）を 1 行含める。

## エラーハンドリング

- `package.json` が存在しない → 「ここは Node.js プロジェクトではないようです。中断します」と提示して終了。あわせて汎用版 `tdd-universal` plugin の利用を案内する。
- フロントエンド寄りだった場合（`vue` / `react` / `svelte` を依存に持ち、`src/components/` が主体）→ 「この plugin はバックエンド前提です。Vue なら `tdd-frontend`、それ以外は `tdd-universal` が適切かもしれません」と提示し、続行可否を確認。
- テストランナーが未導入 → 警告のうえ、最小限の project-settings.md を生成（ユーザーが手動で埋める前提）。「最初のテストがこのリポの流儀を決める」ことを伝える。
- 既存 `$TDD_ROOT/.claude/skills/_shared-tdd/` がある状態で `--force` 未指定 → 承認なしに上書きしない。
