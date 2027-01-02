# 設定ルート（`$TDD_ROOT`）の決め方と使い方

> 正本はリポジトリの `shared/tdd/settings-root.md`。各プラグインの `skills/tdd/references/settings-root.md` は
> `scripts/sync-shared-tdd.sh` で写したもの。プラグイン側を直接直さない。
> 以下の「このプラグイン」は、このファイルを同梱している tdd-* プラグイン（`.claude-plugin/plugin.json` の `name`）を指す。
> スクリプトは `bash "${CLAUDE_PLUGIN_ROOT}/skills/tdd/scripts/find-settings-root.sh" <name> …` の形で呼ぶ（`<name>` はこのプラグインの名前。スキルの allowed-tools は、この引用符付きの形と引用符なしの形の両方を許可している）。

## なぜ分けるか

モノレポでは、スタックごとに別の tdd-* プラグインを使うことがある（例: `backend/` に tdd-go、`frontend/` に tdd-nextjs）。
どちらもリポジトリ直下の `.claude/skills/_shared-tdd/` に書くと、同じ名前のファイル（`project-settings.md` など）がぶつかって、
あとから bootstrap したほうが先の設定を上書きする。読む側も、別スタックの設定を自分のものとして読んでしまう。
そこで、設定を置いたディレクトリを **設定ルート `$TDD_ROOT`** とし、スタックごとに分けられるようにする。

## 用語

- **`$TDD_ROOT`**: 設定ルートの **絶対パス**（スクリプトの `root_abs:`）。Read / Write / `cd` にはこれを使う。Claude Code の Bash は成功した `cd` を次の呼び出しに持ち越すので、相対パスで `cd` すると 2 回目からずれる
- **`settings_root`**: 同じ場所の、リポジトリのルートからの相対パス（スクリプトの `root:`。ルートなら `"."`）。ワークフロー JSON に書き、人に見せるときに使う
- **印**: `project-settings.md` の 1 行目の `<!-- tdd-plugin: <name> -->`。どのプラグインの設定かを見分ける。bootstrap が書く

## 決め方

1. ワークフロー ID が分かっているとき（`/tdd {workflow_id}` での再開、フェーズスキルの呼び出し）は、ワークフロー JSON の置き場所から決める。

   ```bash
   bash "${CLAUDE_PLUGIN_ROOT}/skills/tdd/scripts/find-settings-root.sh" <name> --workflow <workflow_id>
   ```

   リポジトリの中から `.claude/tdd-workflow/workflow-<workflow_id>.json` を探し、それを置いた設定ルート（印がこのプラグインのもの）を使う。作業ディレクトリがどこでも見つかる。
   `none`（終了コード 6）なら、ID を確かめてもらう（停止）。
   `unmarked: <dir>`（終了コード 4）なら、JSON はあるがそこの設定に印が無い（この仕組みより前に作ったもの）。3 の表の `unmarked:` と同じく確かめる。確かめられるのは `/tdd` だけで、フェーズスキル（会話を引き継がない tdd-evacuator を含む）は確かめずに止まり、「`/<name>:tdd <workflow_id>` で再開して、設定に印を足してください」と伝える。

2. それ以外のときは、作業ディレクトリから探す。

   ```bash
   bash "${CLAUDE_PLUGIN_ROOT}/skills/tdd/scripts/find-settings-root.sh" <name>
   ```

   作業ディレクトリからリポジトリのルートまで上へ辿り、印がこのプラグインのものの、最も近い設定を使う。別のプラグインの設定は飛ばす。
   上に無ければ、リポジトリの中（git が見ているファイル。中に置いた別の worktree は見ない。このプラグインのものが無ければ ignore された場所も見る）から、このプラグインの設定を候補として出す。git の管理下でなければ下は探さない。

3. 出力の 1 行目で分岐する。

   | 1 行目 | 扱い |
   |---|---|
   | `root: <dir>` | `$TDD_ROOT` = 次の行の `root_abs:`、`settings_root` = `<dir>` |
   | `candidate: <dir>`（1 行以上） | 作業ディレクトリの祖先ではない場所にある、このプラグインの設定。同じプラグインを別のスタックで使っているだけかもしれないので、黙って使わない。候補を見せて「どれを使うか / この作業ディレクトリのスタック用に新しく bootstrap するか」を聞く（停止）。選ばれたら `$TDD_ROOT` = リポジトリのルート（`repo_root:`）+ `/<dir>` |
   | `unmarked: <dir>` だけ | 印の無い設定（この仕組みより前の bootstrap で作ったもの）。1 行目の見出しと `<dir>` を見せ、「このプラグインの設定か」を確かめる（停止）。そうなら、1 行目に印を足してから `$TDD_ROOT` = `repo_root:` + `/<dir>` とする。印は必須で、足すのを断られたら続行しない（印が無いと、ワークフロー ID から探すフェーズスキルが毎回ここで止まるため）。違うと答えられたら、その `<dir>` は別のプラグインの設定（`other:` と同じ）として扱い、bootstrap に進むならその答えも渡す |
   | `none` | このプラグインの設定が無い。bootstrap を提案する |

   `other: <dir> (<名前>)` の行は、別のプラグインの設定。**読まない**。bootstrap はそこに書かない（下の「置き場所」）。

4. `${CLAUDE_PLUGIN_ROOT}` が解決できない環境では、スクリプトと同じ手順を Glob と Read で行う（`**/.claude/skills/_shared-tdd/project-settings.md` を列挙し、1 行目の印で選ぶ。作業ディレクトリの祖先にあるものだけを黙って使う）。

`/tdd` から呼ばれたフェーズスキルは、引数のワークフロー ID から 1 の手順で決める（会話を引き継がないサブエージェントで動くスキルもあるため、`/tdd` の文脈には頼らない）。

## 使い方

- 設定ファイル: `$TDD_ROOT/.claude/skills/_shared-tdd/{project-settings,workflow-schema,state-machine,commit-convention}.md`
- ワークフローの状態: `$TDD_ROOT/.claude/tdd-workflow/`（スタックごとに分かれるので、別スタックの `current-cycle.json` とぶつからない）
- `project-settings.md` に書くパスとコマンドは、`$TDD_ROOT` を起点にする。コマンドは `cd "$TDD_ROOT" && <コマンド>` で実行する（`$TDD_ROOT` は絶対パスなので何度 `cd` しても同じ場所）
- `.claude/tdd-workflow/` の下のファイルを消す・作る・動かすコマンドも `cd "$TDD_ROOT" && rm .claude/tdd-workflow/…` の形にする（スキルの allowed-tools はこの形で許可している）
- ワークフロー JSON に記録するファイルのパス（`target_files`・`test_file_path`・`implementation_files` など）も `$TDD_ROOT` を起点にする
- git も `cd "$TDD_ROOT" && git …` で実行し、パスは `$TDD_ROOT` 起点のまま渡す（`cd "$TDD_ROOT" && git add internal/service/x_test.go`）。ファイル名を出力する `git log` / `git diff` / `git show` には `--relative` を付け、`$TDD_ROOT` 起点のパスで比べる（`git status --short` は作業ディレクトリからの相対で出るので、`cd` した後ならそのまま比べられる）
- ワークフロー JSON には `settings_root` を書く（必須。書き換えない）。`settings_root` の無い JSON（この仕組みより前に作ったもの）は、JSON を見つけた設定ルートの値（ふつうは `"."`）とみなし、必須キーの確認では欠けていても失敗にしない。次に JSON を書くときに書き足す

## 置き場所（bootstrap）

bootstrap のプラグインごとの手順（走査・承認・生成・ignore）の前後に、次を行う。手順の番号はプラグインごとに違うので、名前で指す。

1. 決め方の 2 のスクリプトを実行する。`root:` があれば、そこが既存の設定（上書きの確認の対象）。
   `candidate:` は既存の設定として扱わない（別のスタックの設定かもしれない。上書きしない）。候補として見せるだけにする。
   `candidate:` があるとき（同じプラグインを別のスタックでも使っている）は、走査で選んだこのスタックのマニフェストのディレクトリ（候補とは別のもの）を既定の置き場所にする。このスタック自体がルートにある（マニフェストがルートにあり、走査でもルートを選んだ）なら、ルートに置いてよい。そのときは承認ゲートで「ルートに置くと、設定の無いほかのスタックからも上へ辿ってこの設定が使われる（設定のあるスタックは、より近い自分の設定が先に選ばれる）」と添えて確かめる。このスタックのマニフェストがルート以外にあるのに置き場所がルートになってしまうとき（マニフェストの場所が決まらないときも含む）だけ、ルートには書かず、どのディレクトリに置くかを聞く（停止）。ルート以外のスタックの設定をルートに置くと、別のスタックからも上へ辿ってその設定を黙って使い、候補も二度と出なくなるため。
2. 既定の置き場所はリポジトリのルート。ただし、ルートに `other:`（別のプラグインの設定）か `unmarked:`（印の無い設定）があるときは、ルートに書かない。上書きもしない。
   `unmarked:` は、その場で見出しと場所を見せて「このプラグインの設定か」を聞く（`/tdd` から答えが渡されていれば聞き直さない）。そうだと答えられたら既存の設定として扱う（上書きの確認の対象。`--force` なら上書きしてよい。印も足す）。違うなら別のプラグインの設定として扱う。
   代わりに、このスタックのディレクトリ（走査で見つけたマニフェストのあるディレクトリ。`go.mod`・`package.json`・`Gemfile`・`Cargo.toml`・`pyproject.toml` など）を置き場所にする案を出し、承認ゲートで一緒に確かめる。
   例: ルートに tdd-go の設定があり、tdd-nextjs が `frontend/package.json` を見つけた → `frontend/.claude/skills/_shared-tdd/` を提案する。
3. スタックのディレクトリもリポジトリのルート（マニフェストがルートにある）で、ルートが別のプラグインに使われているときは、書かずに止まる。
   「ルートの設定は <名前> のもの。このプラグインの設定を置く別のディレクトリを指定するか、どちらかのスタックをディレクトリに分けてください」と伝える。
4. ユーザーがディレクトリを指定したら、そこを置き場所にする。指定先にも `other:` / `unmarked:` があれば 3 と同じく止まる。
5. 置き場所が決まったら（承認ゲートの後、書く前に）、その場所の `.claude/skills/_shared-tdd/project-settings.md` をもう一度確かめる。あれば、印を見たうえで上書きの確認をやり直す（別のプラグインのものなら書かずに止まる）。`--force` でも、別のプラグインの設定と、このプラグインのものだと確かめていない印の無い設定は上書きしない。
6. 書く `project-settings.md` の 1 行目に `<!-- tdd-plugin: <name> -->` を置く。パスとコマンドは置き場所を起点に書く。
7. ワークフローの状態の ignore は `cd "$TDD_ROOT" && git check-ignore -q .claude/tdd-workflow/` で確かめる。`.gitignore` に書く行は `{settings_root}/.claude/tdd-workflow/`。ルートなら `.claude/tdd-workflow/`（先頭に `./` を付けない。付けると何も無視されない）。

## tdd-monorepo との関係

tdd-monorepo は 1 つの設定で複数のエコシステム（Rails と Vue など）を扱うので、設定ルートはリポジトリのルートに限る。
置き場所の 2 で「スタックのディレクトリ」を提案しない。ルートに別のプラグインの設定か印の無い設定があれば、書かずに止まる（backend か frontend の片方に置くと、もう片方のパスとコマンドが全部ずれるため）。
同じリポジトリで別の tdd-* プラグインも使うなら、そのプラグインの設定のほうをスタックのディレクトリに置く。
tdd-monorepo も、印で自分の設定を見分ける。

## 両方のプラグインを有効にするとき

スキル名（`tdd-red` など）はどのプラグインでも同じなので、オーケストレーターは `Skill(<name>:tdd-red, …)` のようにプラグイン名を付けて呼ぶ。ユーザーに案内するコマンドも `/<name>:tdd-refactor` の形にする。
