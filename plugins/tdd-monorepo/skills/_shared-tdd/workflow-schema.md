# ワークフロー状態スキーマ（正準・単一情報源）— retail-hub

> `$TDD_ROOT/.claude/tdd-workflow/workflow-{id}.json` と `current-cycle.json` の唯一の正しい形。
> 全スキルはこのスキーマで読み書きする。キー名の別名・揺れは禁止。
> モノレポのため `ecosystem`（backend / frontend）が必須。

## キー名の固定（別名禁止）

| 概念 | 正準キー | 禁止する別名 |
|---|---|---|
| サイクル計画 | `cycle_plan` | ~~`cycles_plan`~~ |
| TODOタスクID | `todo_task_id` | ~~`todo_task_ids`~~ |
| 進捗位置 | `current_cycle` | （省略禁止・必須） |
| エコシステム | `ecosystem` | （`backend` / `frontend`。省略禁止） |

## workflow-{id}.json スキーマ

```jsonc
{
  "schema_version": 1,
  "workflow_id": "tdd-YYYYMMDD-HHMMSS",
  "settings_root": ".",                      // 設定ルート（$TDD_ROOT。リポジトリのルートからの相対、ルートなら "."）。/tdd の Phase 0 で決めた値
  "status": "planning_done | in_progress | done",
  "task_title": "string",
  "task_content": "string",
  "task_content_history": [],                // 任意。tdd-workflow-update が task_content を上書きした際の旧値
  "task_source": "notion | free-text | conversation-context",
  "notion_url": "string | null",
  "ecosystem": "backend | frontend",         // Rails(api/) か Vue(web/) か（Phase2 で判定）
  "target_files": {
    "implementation": ["api/app/... | web/src/..."],
    "test": ["api/spec/models/lead_spec.rb", "api/spec/requests/leads_spec.rb"],   // サイクルごとに異なりうるので配列（ecosystem に応じて *_spec.rb か *.spec.ts）
    "factories": ["api/spec/factories/*.rb"],   // backend のみ
    "mocks": ["web/src/testUtils/mocks/handlers/..."]  // frontend のみ
  },
  "patterns": {                               // 既存コードから抽出した踏襲ルール
    "spec_kind": "model | request | service | resource | worker | policy | component | composable | store | util",
    "multi_tenant": true,                      // backend: tenant scope が要るか
    "openapi_contract": true,                  // backend request spec: assert_response_schema_confirm
    "uses_api": true,                          // frontend: MSW handler が要るか
    "test_helpers": "include_context 'with current user' / render + user-event + MSW"
  },
  "user_instructions": "string",
  "run_mode": "phase-stop | auto",            // 既定 "phase-stop"
  "cycle_plan": [
    {"cycle": 1, "title": "string", "kind": "spec の種別 + 正常系/異常系/境界"}
  ],
  "total_cycles": 0,
  "current_cycle": 1,
  "todo_task_id": "string",
  "completed_cycles": [
    {"cycle_number": 1, "title": "string", "ecosystem": "backend | frontend", "commit": "sha", "test_file_path": "...", "implementation_files": ["..."]}
  ],
  "coverage_review": null,                    // 完了後は {"before": 0, "after": 0, "added": ["..."], "commit": "sha", "completed_at": "ISO8601"}
  "created_at": "ISO8601",
  "updated_at": "ISO8601"
}
```

### 必須キー（計画フェーズ完了＝これらが揃うこと）

`schema_version, workflow_id, settings_root, status, task_title, task_content, task_source, ecosystem,
target_files, patterns, user_instructions, run_mode, cycle_plan, total_cycles, current_cycle,
todo_task_id, completed_cycles, created_at, updated_at`

計画フェーズは上記をすべて満たす JSON を Write して完了とする（1つでも欠ければ未完了）。
ただし `settings_root` はこの仕組み（0.2.0）より前の JSON には無い。再開時に欠けていたら、JSON を見つけた設定ルートの値（ふつうは `"."`）とみなして失敗にせず、次に JSON を書くときに書き足す。

## current-cycle.json スキーマ（進行中サイクルのみ）

```jsonc
{
  "workflow_id": "tdd-YYYYMMDD-HHMMSS",
  "cycle_number": 3,
  "ecosystem": "backend | frontend",          // ワークフローの ecosystem を引き継ぐ
  "phase": "red | green | refactor",          // "commit" は付けない（commit 完了でこのファイル削除）
  "test_file_path": "string",
  "test_case_count": 0,                       // Red 完了時点の test_file_path 内のケース数（backend=RSpec の it / specify / example、frontend=Vitest の it( / test( / it.each / test.each の定義数）。Evac(review) が増加を検出する基準値
  "test_details": {"total": 0, "passed": 0, "failed": 0, "error_type": "...", "error_message": "..."},
  "implementation_files": ["..."],            // green 以降
  "refactor_details": { },                    // refactor 以降（空オブジェクト不可）
  "retry_count": 0,
  "created_at": "ISO8601",
  "updated_at": "ISO8601"
}
```

- commit 完了時に `current-cycle.json` を削除し、`completed_cycles` に移す。
- 次サイクルの Red 入口は「`current-cycle.json` 不在」を前提条件に検証する。
