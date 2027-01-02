---
name: tdd-coverage-overlap
description: pytest-cov の coverage context（line + branch）でテストの意味的な重複（担保の重複・包含）を検出し、担保を減らさない範囲で削除・統合候補を提示する。編集は承認後のみ。構文的な重複を扱う tdd-optimize を補う。「重複しているテストを整理して」と頼まれたときに手動で使う（/tdd からは自動では呼ばれない）。
argument-hint: <workflow_id_or_file_path> [test_file_path]
model: opus
allowed-tools:
  - Bash(bash ${CLAUDE_PLUGIN_ROOT}/skills/tdd/scripts/find-settings-root.sh:*)
  - Bash(bash "${CLAUDE_PLUGIN_ROOT}/skills/tdd/scripts/find-settings-root.sh":*)
  - Read
  - Write
  - Edit
  - Bash(docker:*)
  - Bash(git:*)
  - Bash(jq:*)
  - Grep
  - Glob
examples:
  - input: /tdd-coverage-overlap tdd-20260613-101500
    description: ワークフローの全テストで担保重複を検知
  - input: /tdd-coverage-overlap taskcli/tests/test_task_schemas.py
    description: スタンドアロン - 単一ファイルの担保重複を検知
---

> `$TDD_ROOT` は設定ルート（`.claude/skills/_shared-tdd/` を置いたディレクトリ）の絶対パス。決め方と使い方は `${CLAUDE_PLUGIN_ROOT}/skills/tdd/references/settings-root.md`。引数にワークフロー ID があれば `bash "${CLAUDE_PLUGIN_ROOT}/skills/tdd/scripts/find-settings-root.sh" tdd-python --workflow <id>` で、無ければ `bash "${CLAUDE_PLUGIN_ROOT}/skills/tdd/scripts/find-settings-root.sh" tdd-python` で決める（`/tdd-python:tdd` の文脈には頼らない）。ワークフロー ID で探して `unmarked:`（exit 4）が返ったら、確かめずに止まり、「`/tdd-python:tdd <workflow_id>` で再開して、設定に印を足してください」と伝える。別のプラグインの設定（1 行目の `<!-- tdd-plugin: … -->` が違うもの）は読まない。コマンドと git は `cd "$TDD_ROOT" && …` で実行し、パスは `$TDD_ROOT` 起点で扱う（ファイル名を出す `git log` / `git diff` には `--relative`）。

taskcli のテスト群の「担保内容の重複」を Coverage 精密モードで検知し、削除/統合候補をユーザー承認のうえ適用する。
（旧版の AST / Mutation モードは廃止。AST は過剰検出で実用に耐えず、Mutation は数十分〜時間かかり単発運用専用だったため、日常運用に適した Coverage 一本に絞った。）

> このスキルは承認後にファイルを編集する（`agent: Explore` を付けない — Explore は Write/Edit を持たず、承認後の適用が空振りする）。
> tdd-optimize との違い: optimize=構文重複（同型 test を parametrize 集約）、本スキル=セマンティック重複（命名が違っても line+branch カバレッジ集合が同じ＝実質同じ担保）。両方使うなら coverage-overlap が先（削除してから集約）。

## 共通契約
このセッションでまだ読んでいない（または compact 後で内容が手元にない）ときだけ Read する。`/tdd-python:tdd` から続けて呼ばれた場合は読み込み済み。
- `$TDD_ROOT/.claude/skills/_shared-tdd/project-settings.md`（現行構成・docker 実行・pytest-cov 未導入）
- `$TDD_ROOT/.claude/skills/_shared-tdd/state-machine.md`

## 前提ツール: pytest-cov（必須）
Coverage モードは pytest-cov に依存する。未導入のままでは動かない（「うまく働かない」の主因）。

## モード判定（引数）
- `$0` が `tdd-` → `workflow-{id}.json` の `completed_cycles` から `test_files`（`$1` で限定）。
- `$0` がファイルパス → `test_files=[$0]`、`workflow_id="standalone-{date +%Y%m%d-%H%M%S}"`。
- ワークフローモードの入口ゲート: `current-cycle.json` が不在（サイクル進行中でない）であること。進行中に実行すると未コミットの Red / Green を巻き込むので中断。
- スコープ: 確定した `test_files` 以外を対象にしない（以降の Grep/Read/pytest はこの集合のみ。範囲外のテストを削除候補に含めると、ユーザーが意図しない担保を失う）。

## SP1: Pre-flight（pytest-cov 確認 + ベースライン）
1. `grep -E "pytest-cov" taskcli/pyproject.toml` で確認。未導入なら提示：
   ```
   pytest-cov が未導入です。Coverage モードには必須です。
   [i] 導入する（pyproject に追加 → イメージ再ビルド） / [n] 中断
   ```
   `[i]` の場合は 2段階（どちらか欠けると docker 実行で反映されない）:
   - `cd taskcli && docker compose run --rm app poetry add --group dev pytest-cov`
   - `cd taskcli && docker compose build`（依存はイメージに焼かれるため再ビルド必須）
2. ベースライン: `cd taskcli && docker compose run --rm app pytest -v {test_files の rel パス}` 全 pass を確認（失敗なら修正後に再実行を案内し中断）。passed数 / 実行時間 / 各ファイル行数を記録。

## SP2: Collection（coverage コンテキスト取得）
> docker-compose は `.:/app`（taskcli/ ↔ /app）を双方向マウントするので、コンテナ内生成物はホストの `taskcli/` 直下に現れる。パスはそれ前提。

```bash
cd taskcli && docker compose run --rm app sh -c "\
  pytest --cov=taskcli --cov-branch --cov-context=test --cov-report= {test_files rel} && \
  coverage json --show-contexts -o .coverage-contexts.json"
```
- `--cov-branch` 必須（line だけでは if/else の片側担保を見落とす）。
- `--cov-context=test` でテストごとのカバー行が記録される。
- `.coverage-contexts.json` をホストで Read/jq し、各 `test_id` の担保集合を構築：
  ```
  coverage_sets[test_id] = { (file_path, line_no, branch_arc), ... }
  ```
  contexts が空なら pytest-cov の `--cov-context=test` が効いていない → バージョン/設定を確認（トラブルシュート参照）。

## SP3: Analysis（重複/包含）
担保集合（line+branch arc）で判定。確度は「中」（カバレッジは assertion の中身を見ないため）：
- 完全重複 (A==B): 片方を消しても担保不変。
- 完全包含 (A⊊B): A を消しても B が同じ担保を継続。
- 高重複 (Jaccard≥0.9): 差分が意味的に必要か要レビュー。
- parametrize 内重複: 各エントリの担保集合が一致 → 設計見直し warning（削除はしない）。
検出ゼロなら「担保重複なし」で終了。

## SP4: Planning（承認・必須）
候補ごとに「対象 / 残す側 / 担保集合の Before-After」を提示。
限界を明示する: カバレッジ一致でも assertion の値が違えば担保は異なる → 削除候補は人間が assertion 内容を確認してから承認。
承認まで SP5 を開始しない・変更しない：`[Enter/y] 全実行 / [e] 番号指定 / [d] 詳細（担保集合表示） / [n] キャンセル`。

## SP5: Execution & Verification
1. 承認ステップを Edit で適用（削除＝関数ブロック削除 / 統合＝parametrize 集約）。
2. 再実行で全 pass。
3. 担保維持の検証（必須）: 削除後に再度 coverage を取り、line+branch 和集合が減っていないことを確認。減っていたら該当ステップを Edit でロールバック（その削除は誤判定）。
4. 残テスト3件を個別実行で独立性確認。
5. レポートを `$TDD_ROOT/.claude/tdd-workflow/overlap-report-{workflow_id}-{date}.md` に Write（メトリクス表・適用アクション・担保保証検証・残レビュー項目）。`$TDD_ROOT` は絶対パスなので、作業ディレクトリがどこでも同じ場所に書ける。

## 原則
- スコープを守る（`test_files` 外を対象にしない）。
- 担保を減らさない（削除後に line+branch 和集合が減ったらロールバック。減った時点でその削除は誤判定）。
- 「カバレッジ一致≠担保一致」（assertion 中身は見えない。削除候補は人間が assertion を確認）。
- 承認必須。

## トラブルシュート（うまく動かない時）
- `--cov` でエラー / `unrecognized arguments` → pytest-cov 未導入か、`docker compose build` 未実行（イメージに反映されていない）。SP1 の2段階を実施。
- `.coverage-contexts.json` が出ない / contexts が空 → `--cov-context=test` 指定漏れ、または成果物がホストに見えていない（compose の `.:/app` マウントと CWD を確認）。
- 全テストが同一ファイルで担保が粗い → `--cov-branch` で arc を見ているか確認。それでも粗ければ Coverage の限界（assertion 差は見えない）として要レビュー扱い。
