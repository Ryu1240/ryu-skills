# 設定ルート（`$TDD_ROOT`）の決め方と使い方

> 正本はリポジトリの `shared/tdd/settings-root.md`。各プラグインの `skills/tdd/references/settings-root.md` は
> `scripts/sync-shared-tdd.sh` で写したもの。プラグイン側を直接直さない。
> 以下の「このプラグイン」は、このファイルを同梱している tdd-* プラグイン（`.claude-plugin/plugin.json` の `name`）を指す。

## なぜ分けるか

モノレポでは、スタックごとに別の tdd-* プラグインを使うことがある（例: `backend/` に tdd-go、`frontend/` に tdd-nextjs）。
どちらもリポジトリ直下の `.claude/skills/_shared-tdd/` に書くと、同じ名前のファイル（`project-settings.md` など）がぶつかって、
あとから bootstrap したほうが先の設定を上書きする。読む側も、別スタックの設定を自分のものとして読んでしまう。
そこで、設定を置いたディレクトリを **設定ルート `$TDD_ROOT`** とし、スタックごとに分けられるようにする。

## 決め方

1. このプラグインの同梱スクリプトで探す（`<name>` はこのプラグインの名前）。

   ```bash
   bash "${CLAUDE_PLUGIN_ROOT}/skills/tdd/scripts/find-settings-root.sh" <name>
   ```

   作業ディレクトリからリポジトリのルートまで上へ辿り、最も近い設定のうち、印がこのプラグインのものを使う。上に無ければ、リポジトリのルートから下を探す。
   印は `project-settings.md` の 1 行目の `<!-- tdd-plugin: <name> -->`。bootstrap が書く。

2. 出力の 1 行目で分岐する。

   | 1 行目 | 扱い |
   |---|---|
   | `root: <dir>` | `$TDD_ROOT = <dir>`。`found_by: down` なら「`<dir>` の設定を使います」と一言伝える |
   | `ambiguous: <dir>`（複数行） | どれを使うかユーザーに選んでもらう（停止） |
   | `unmarked: <dir>` だけ | 印の無い設定（この仕組みより前の bootstrap で作ったもの）。1 行目の見出しと `<dir>` を見せ、「このプラグインの設定か」を確かめる。そうなら `$TDD_ROOT = <dir>` とし、1 行目に印を足してよいかを聞いて、承認されたら足す。違うなら `none` と同じ扱い |
   | `none` | このプラグインの設定が無い。bootstrap を提案する |

   `other: <dir> (<名前>)` の行は、別のプラグインの設定。**読まない**。bootstrap はそこに書かない（下の「置き場所」）。

3. `${CLAUDE_PLUGIN_ROOT}` が解決できない環境では、スクリプトと同じ手順を Glob と Read で行う（`**/.claude/skills/_shared-tdd/project-settings.md` を列挙し、1 行目の印で選ぶ）。

`/tdd` から呼ばれたフェーズスキルは、`/tdd` が決めた `$TDD_ROOT`（ワークフロー JSON の `settings_root`）をそのまま使い、探し直さない。単独で呼ばれたときだけ、この手順で決める。

## 使い方

- 設定ファイル: `$TDD_ROOT/.claude/skills/_shared-tdd/{project-settings,workflow-schema,state-machine,commit-convention}.md`
- ワークフローの状態: `$TDD_ROOT/.claude/tdd-workflow/`（スタックごとに分かれるので、別スタックの `current-cycle.json` とぶつからない）
- `project-settings.md` に書くパスとコマンドは、`$TDD_ROOT` を起点にする。コマンドは `cd "$TDD_ROOT" && <コマンド>` で実行する。`$TDD_ROOT` が `.` なら、これまでどおりリポジトリのルートから
- git の操作（`git add`・`git commit`・`git diff`）はリポジトリ全体に効く。パスを渡すときは、リポジトリのルートからのパス（`$TDD_ROOT/` を前に付けたもの）にする
- ワークフロー JSON には `settings_root`（リポジトリのルートからの相対。ルートなら `"."`）を書く。再開時はこの値を正とする。`settings_root` の無い JSON（この仕組みより前に作ったもの）は `"."` とみなす

## 置き場所（bootstrap）

1. 決め方の 1 のスクリプトを実行し、`root:` があれば既存の設定として扱う（上書きは bootstrap の既存の確認どおり）。
2. 既定の置き場所はリポジトリのルート。ただし、ルートに `other:`（別のプラグインの設定）があるときは、ルートに書かない。上書きもしない。
   代わりに、このスタックのディレクトリ（このプラグインが走査で見つけたマニフェストのあるディレクトリ。`go.mod`・`package.json`・`Gemfile`・`Cargo.toml`・`pyproject.toml` など）を `$TDD_ROOT` にする案を出し、承認を得てから書く。
   例: ルートに tdd-go の設定があり、tdd-nextjs が `frontend/package.json` を見つけた → `frontend/.claude/skills/_shared-tdd/` を提案する。
3. スタックのディレクトリもリポジトリのルート（マニフェストがルートにある）で、ルートが別のプラグインに使われているときは、書かずに止まる。
   「ルートの設定は <名前> のもの。このプラグインの設定を置く別のディレクトリを指定するか、どちらかのスタックをディレクトリに分けてください」と伝える。
4. ユーザーがスタックのディレクトリを指定したら、そこを `$TDD_ROOT` にする。指定先にも `other:` があれば 3 と同じく止まる。
5. 書く `project-settings.md` の 1 行目に `<!-- tdd-plugin: <name> -->` を置く。パスとコマンドは `$TDD_ROOT` を起点に書く。
6. ワークフローの状態の ignore は `$TDD_ROOT/.claude/tdd-workflow/` に対して確かめる（`git check-ignore -q "$TDD_ROOT/.claude/tdd-workflow/"`）。`.gitignore` に書くなら `$TDD_ROOT/.claude/tdd-workflow/`（ルートなら `.claude/tdd-workflow/`）。

## tdd-monorepo との関係

tdd-monorepo は 1 つの設定で複数のエコシステム（Rails と Vue など）を扱うので、設定ルートはリポジトリのルートのまま使う。
同じリポジトリで別の tdd-* プラグインも使うなら、そのプラグインの設定はスタックのディレクトリに置く（上の 2）。
tdd-monorepo も、印で自分の設定を見分ける。
