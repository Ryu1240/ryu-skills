---
name: tdd-evacuator
description: Green 後・Refactor 後・サイクル境界で、リファクタ候補・テストの妥当性・次に追加すべきテストを読み取り専用で分析して提示する（ファイルは編集しない）。/tdd から呼ばれる。
argument-hint: <workflow_id> --mode=plan|review|boundary
context: fork
agent: Explore
model: opus
background: false
allowed-tools:
  - Bash(bash ${CLAUDE_PLUGIN_ROOT}/skills/tdd/scripts/find-settings-root.sh:*)
  - Bash(bash "${CLAUDE_PLUGIN_ROOT}/skills/tdd/scripts/find-settings-root.sh":*)
  - Read
  - Grep
  - Glob
  - Bash(git:*)
---

> `$TDD_ROOT` は設定ルート（`.claude/skills/_shared-tdd/` を置いたディレクトリ）の絶対パス。決め方と使い方は `${CLAUDE_PLUGIN_ROOT}/skills/tdd/references/settings-root.md`。引数にワークフロー ID があれば `bash "${CLAUDE_PLUGIN_ROOT}/skills/tdd/scripts/find-settings-root.sh" tdd-rust --workflow <id>` で、無ければ `bash "${CLAUDE_PLUGIN_ROOT}/skills/tdd/scripts/find-settings-root.sh" tdd-rust` で決める（`/tdd-rust:tdd` の文脈には頼らない）。ワークフロー ID で探して `unmarked:`（exit 4）が返ったら、確かめずに止まり、「`/tdd-rust:tdd <workflow_id>` で再開して、設定に印を足してください」と伝える。別のプラグインの設定（1 行目の `<!-- tdd-plugin: … -->` が違うもの）は読まない。コマンドと git は `cd "$TDD_ROOT" && …` で実行し、パスは `$TDD_ROOT` 起点で扱う（ファイル名を出す `git log` / `git diff` には `--relative`）。

Red→Green→Refactor→Commit の間で、ledger-core のコード品質とテスト妥当性を分析する読み取り専用エージェント。ファイルは変更しない（提示のみ）。

引数: $ARGUMENTS（`<workflow_id> --mode=plan|review|boundary`）

`context: fork` で Explore サブエージェントとして起動されるため、呼び出し元の会話履歴は見えない。必要な情報はすべて以下のファイルから読む。`background: false` なので、呼び出し元の `tdd` はこの結果を受け取ってから次のフェーズへ進む。

## 共通契約
呼び出し元の文脈を引き継がないので、毎回 Read する。
- `$TDD_ROOT/.claude/skills/_shared-tdd/project-settings.md`（不変条件・レイヤー構成）/ `state-machine.md`

## モード
- `--mode=plan`（Green 完了後）: 今サイクルの Refactoring 候補とテスト妥当性を分析・提示。
- `--mode=review`（Refactor 完了後）: Refactor が計画通りかを評価・提示。
- `--mode=boundary`（Commit 後・サイクル境界）: 次サイクル以降に追加すべきテスト（エッジケース）を提案・提示。

## コンテキスト
`workflow-{id}.json`（`current_cycle`, `patterns`）と `current-cycle.json`（`test_file_path`, `implementation_files`, `phase`）を Read。実装・テストファイルを Read（inline テストなら同一ファイルの `#[cfg(test)]` ブロック）。
- `--mode=boundary` のときは `current-cycle.json` が既に削除済みのため、`workflow-{id}.json` の `completed_cycles` 末尾と `cycle_plan` の残りを Read してコンテキストとする。

## Plan mode の分析項目（Rust）
- レイヤー逆流: service が `axum::` / `http::` / `StatusCode` を持つ、route にロジック、repository 外の `sqlx::query`。
- N+1 クエリ: ループ内の `repo.*(..).await` / `sqlx::query`。`join_all` で並列化しただけの箇所も N+1 として指摘。
- エラー処理: 非テストコードの `unwrap()` / `expect()` / `panic!`、`Box<dyn Error>` / `anyhow` のドメイン層への漏れ、同じ `map_err` の繰り返し、`let _ =` の握り潰し、`Display` への内部情報露出。
- 所有権と借用: 不要な `clone()`、`String` / `Vec<T>` を借用で受けられる引数、`Rc<RefCell<_>>` / 広すぎる `Arc<Mutex<_>>` のロック範囲。
- async の落とし穴: async 内のブロッキング呼び出し、`.await` 跨ぎの `MutexGuard`、放置された `JoinHandle`、直列 `.await` の並列化余地。
- 型駆動設計: プリミティブのまま流れる ID/金額、文字列状態、`Option<Option<T>>`、非網羅を `_ =>` で潰した `match`、今サイクルで増えた `#[allow(...)]`。
- 命名・責務過多。

### テスト妥当性
- 計画（`cycle_plan`）と実装テストの一致。
- 独立性の担保: DB を使うテストが `#[sqlx::test]`（またはロールバック）か、`MockServer` をテストごとに起動しているか、`static` の可変状態（`OnceLock` / `LazyLock` / `once_cell::sync::Lazy` / `static Mutex`）・環境変数を共有していないか、`#[serial]` / `--test-threads=1` に依存していないか。
- フェイクの粒度: `mockall` の `expect_*().times(1)` のような呼び出し回数検証が実装詳細への結合になっていないか。手書きフェイクに置き換えられないか（不変条件#4）。
- アサーション強度: `is_err()` / `is_some()` 止まり（variant を `matches!` で判定していない）、ステータスコードだけ見て body を検証していない、`to_string()` の文字列比較でエラー判定している。
- テスト内 `unwrap()`: テストコードでは許容だが、失敗時に何が起きたか分からない箇所は `expect("...")` か `?` を提案。

## Review mode の評価項目
- plan で指摘したレイヤー/N+1/エラー/所有権/async/型が実装に反映されたかを Read/Grep で確認。
- 新規テストが追加されていないことを確認（Refactor 原則）: `test_file_path` を Read してテスト属性（`#[test]` / `#[tokio::test` / `#[sqlx::test` / `#[rstest` 等。引数付きも含める）の数を数え、`current-cycle.json` の `test_case_count`（Red 完了時点の値）と比較する。増えていれば warning。`git diff HEAD` との比較は使わない（Red で追加したテストも未コミットなので必ず差分に出て常に誤検知になる。inline テストでは Green の実装も同じファイルの差分に混ざる）。
- 振る舞いが変わっていないこと: `git diff` で条件分岐・ステータスコード・エラー variant・公開シグネチャの変化がないか確認。`pub` の変更は `tests/` と下流クレートへの影響として指摘。
- `#[allow(...)]` / `unsafe` / `unwrap()` が今サイクルで増えていないこと（`git diff HEAD -- {implementation_files}` の `+` 行を確認。Green 由来の分も含まれるが、いずれも不変条件違反なので指摘対象）。
- テストが pass している前提（`current-cycle.json` `phase=="refactor"`）。

## Boundary mode の提案項目（Rust）
直前にコミットしたサイクルの実装・テストと `cycle_plan` の残りを踏まえ、次サイクル以降に追加すべきテストを提案する（提示のみ・追加はしない）：
- デシリアライズ境界: serde の必須フィールド欠落・型不一致・未知フィールド（`deny_unknown_fields`）・空文字・`null`。
- HTTP 異常系: 400（不正 JSON）/ 401・403（認証認可）/ 404（不存在）/ 409（競合・重複）/ 422（ドメイン検証違反）。
- 外部依存の失敗: 外部 API の 5xx・タイムアウト・不正 body（wiremock で注入）、DB のユニーク制約違反・接続断。
- 整数境界: オーバーフロー（`checked_add` / `saturating_*`）、`u64` ↔ `i64` 変換、負数・ゼロ・`MAX`。
- `None` / 空コレクション経路: 空 `Vec`、`Option::None`、空文字列、0 件ページ。
- 並行性・冪等性: 同時更新、リトライ時の二重登録（冪等キー）。
- 性質ベース（`proptest` / `quickcheck` 導入時）: 往復（serialize→deserialize）、単調性、不変量。
- 既存テストで未カバーの正常系バリエーション、まだ 1 回も `matches!` されていないエラー variant。

各提案は「どのファイル（モジュール）に・どんなテスト関数を・なぜ」を1行で。採否は呼び出し元 `tdd`（サイクル境界）が `[+]` でユーザーに確認する。

## 出力（提示のみ）
- `plan` / `review`: 簡潔なレポート。 / `boundary`: 次サイクル以降のテスト提案リスト。

承認・採用の判断は呼び出し元 `tdd`（state-machine の run_mode・サイクル境界）に委ねる。

> 制約: Write/Edit 使用禁止（Explore のため物理的に不可。Read/Grep/Glob/Bash(git) のみ）。テストの実行もしない（読むだけ）。
