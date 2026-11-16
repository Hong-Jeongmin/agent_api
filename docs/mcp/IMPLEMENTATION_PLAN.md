# MCP Implementation Plan

## Phase 0: verified baseline

Completed from repository inspection. The current checkout has Hub/FastAPI, React, native in-process tools, SQLite Run/Artifact tracking, HITL for selected operations, and no Windows Agent source/channel, auth identity, or organization model. The official Python SDK API was checked against the current stable v2 line and installed package `mcp==2.3.0`; the project pins that exact version. The SDK documentation confirms `Client(StdioServerParameters(...))` and async `list_tools`/`call_tool` under an async context.

## First vertical slice delivered

- Static reviewed JSON server record, enabled and approved for the bundled example only.
- Fixed server entrypoint allowlist; no request/model-controlled command, path, or env.
- MCP `tools/list` discovery, JSON Schema conversion, namespace collision detection, and read-only registry endpoints.
- Existing yield analysis Anthropic tool loop sees MCP tools alongside native tools and dispatches their results through the same `tool_result` continuation.
- Stdio invocation has an 8-second bound, SDK-managed subprocess cleanup, normal WATI Run tracking, and redacted Run input/output summaries.
- Bundled read-only yield delta example and developer guide.

## Phase 1: Local Agent channel skeleton

Chooses and implements the dispatch transport the Phase 0 topology left as "a required future
component" — see `LOCAL_AGENT_DESIGN.md` for the comparison (long-polling vs. persistent socket vs.
message broker) and the decision. Delivered:

- Durable `RuntimeAgent` / `RuntimeJob` tables in the existing hub metadata store (no new database).
- `POST /runtime/agents/enroll`, `/{id}/heartbeat`, `GET /runtime/agents` — enrollment and diagnostic
  listing, added to the existing `/runtime` router (7.6 Local Runtime), not a new one.
- `POST /runtime/agents/jobs`, `GET /runtime/agents/jobs/lease`, `/{id}/ack`, `/{id}/complete`,
  `/{id}/fail`, `GET /{id}`, `GET /{id}/wait` — the job lease/ack/complete round trip, with lease-expiry
  reclaim (job reverts to `pending` if an Agent leases but never acks) and an execution timeout (acked
  job with no result is marked `timeout` rather than blocking the Hub-side waiter forever).
- An admin kill switch: an agent's `disabled` status is checked on every lease attempt and takes effect
  immediately, independent of any validation pipeline.
- `backend/tests/test_runtime_agents.py` covering enroll/heartbeat, the full lease→ack→complete round
  trip via the HTTP API, lease-expiry reclaim, job timeout, and rejecting a `complete`/`fail` call from
  the wrong agent.

Still not done — unchanged from "Explicitly deferred" below except where narrowed: no real Windows Agent
executable calls these endpoints yet (tests and manual `curl` are the only callers); no authenticated
enrollment (`owner` is free text); `RuntimeJob` dispatch is not wired into
`orchestrator/agentic_analysis.py`'s tool loop (that still runs in-process via `stdio.py`); no
per-package execution sandbox or hash/signature-pinned distribution to the Agent; no canary validation
stage; no UI panel.

## Phase 2: Package submission skeleton

Implements the "Package registration" row below for the one case that does not need the deferred
auth/org model — see `PACKAGE_SUBMISSION.md` for the full design. Delivered:

- An `McpPackage` table (one row per submitted `server_id`+`version`, versions immutable once submitted)
  in the existing hub metadata store.
- `POST /mcp/packages/submit` — synchronous manifest check, namespace-collision check, spawn +
  `tools/list` + schema validation, and an optional declared smoke call, all recorded in
  `validation_log`; a validation failure is a returned status, never a thrown error.
- `GET /mcp/packages`, `GET /mcp/packages/{id}` — admin review surface: full validation log, pinned
  hash, and discovered tool schemas, with no need to re-run anything to decide.
- `POST /mcp/packages/{id}/approve`, `/reject`, `/enable`, `/disable`, `/revalidate` — the
  `validated -> approved -> enabled` state machine, a single-active-version-per-`server_id` rule
  (enabling one version demotes any other enabled version of the same server, giving a no-redeploy
  rollback), and a kill switch independent of validation.
- `backend/app/mcp/registry.py`'s `discover_tools()`/`registry_snapshot()` extended to merge enabled
  packages with the static `registry.json` servers — **no change to
  `orchestrator/agentic_analysis.py`**: approving and enabling a package is the entire path to the
  agentic loop seeing its tools.
- `backend/app/mcp/stdio.py` re-verifies a package's SHA-256 against the file on disk on every single
  spawn (not only at validation), and runs it with the package's own directory as its working directory.
- `backend/tests/test_mcp_packages.py`: 13 tests covering the full validated→approved→enabled→visible
  round trip, every validation failure state, the single-active-version demotion, the disable kill
  switch, and hash-mismatch detection on revalidation after an on-disk edit.

Still not done — see `PACKAGE_SUBMISSION.md`'s "What is essential ... vs. deferred": no multi-file/
dependency packages (one Python file only), no authenticated submission (`owner` is free text), no
execution sandbox beyond a per-package working directory (plain Hub-host subprocess, same as the
static example), no canary stage against a real `RuntimeAgent`, no malware/static-analysis scanning,
no UI panel.

## Phase 3: Tool Contract — the common submission form

Submitted tools are all wafer-test work with different internals, so Phase 2's free-form `server.py`
upload would have let input names, output shape and data access drift per submitter. `TOOL_CONTRACT.md`
fixes all three and the form enforces them. Delivered:

- `backend/app/mcp/contract.py`: the standard input vocabulary (the names
  `orchestrator/analysis_toolbox.py` and the native tools already use), domain categories, the
  `summary`/`data` output shape, the scaffold generator (`render_scaffold`), and the two validation
  checks (`check_schema_contract`, `check_output_contract`).
- `GET /mcp/packages/contract` (form vocabulary) and `POST /mcp/packages/scaffold` (declarations → code);
  `submit` now stores `domain_category`/`tools` declarations in the manifest.
- Validation gains step 5b/6b → `contract_violation` (every finding reported at once).
- Read-only Lot data API for packages: `GET /data/lots/{lot_id}/die|wafers|bins` (`routes_data.py`,
  SQL kept in `tools/yield_db_tools.py::read_lot_tables`), reached by the scaffold's inlined `wati_*`
  helpers through `WATI_HUB_URL`, which `stdio.py::_spawn_env` now sets from `Settings.hub_public_url`
  (minimal inherited env otherwise).
- `/mcp-packages` form rebuilt as four sections (meta → tool declarations with standard-param checkboxes →
  generated code → smoke test pre-filled from contract example values); detail panel shows category and
  declared tools.
- Tests: `test_mcp_contract.py` (scaffold compiles and really runs as an MCP server, output passes the
  contract, each check rejects what it should, end-to-end `contract_violation`), data-route tests,
  existing package tests updated to the contract shape.

Deferred from this phase: folding results into `AnalysisToolbox.findings` via `finding_key` (stored
only), `artifact` output, access tokens on `/data`, multi-file packages.

## Phase 4: Developer kit (.zip)

Lets a developer work offline, in their own editor, with an LLM (Claude Code or otherwise) driving
`server.py`'s implementation from a project folder's instructions — rather than in the web form's
textarea. See `TOOL_KIT.md`. The submission format does not change: the zip is a development envelope
around the same `manifest.json` + `server.py` the form already produces and `POST /mcp/packages/submit`
already accepts.

- `backend/app/mcp/contract.py`: vocabulary (`STANDARD_PARAMS` enums) now loads from the `simulation`
  catalog when importable and falls back to a bundled `contract_data.json` snapshot otherwise — the one
  change needed so this file can be vendored into a kit that has no access to `simulation/`.
- `backend/app/mcp/kit_template/`: the kit's static contents — `CLAUDE.md`/`AGENTS.md` (the harness
  instructions: contract rules, what may/may not be edited, completion definition), `README.md`,
  `wati_kit/` (`validate.py` reproducing the Hub's spawn→discover→contract→smoke→contract steps against
  either a real Hub or the bundled `mock_hub.py`; `submit.py`; `contract.py`, vendored byte-for-byte from
  the Hub's own file), `tests/test_tool.py` (contract assertions + a developer TODO).
- `backend/app/mcp/kit.py`: `build_kit(...)` assembles the zip in memory — template files + a
  `render_scaffold`-generated `server.py` and matching `manifest.json` + fixture data pulled live from
  the simulation Lot `ABC123` (die parquet, wafer/bin summaries, full test-item ontology) so the bundled
  mock Hub serves real numbers. `read_kit_submission(...)` reads only `manifest.json`/`server.py` back
  out of an uploaded zip (2 MB cap each, no extraction to disk, `contract_version` compatibility check).
- `POST /mcp/packages/kit` (download) and `POST /mcp/packages/submit-kit` (upload) on the existing `/mcp`
  router; the upload route is a sync `def` deliberately — an `async def` route runs on the main event
  loop, where `stdio.py`'s synchronous `asyncio.run()` calls raise "cannot be called from a running
  event loop" (sync routes run in FastAPI's thread pool instead).
- `/mcp-packages` form: a "키트 다운로드(.zip)" button next to the scaffold generator, and a drop
  zone/file picker to submit a finished kit zip directly.
- `backend/tests/test_mcp_kit.py`: kit contents and byte-identical vendored contract; the vendored
  contract really imports with no `simulation` on the path; `python -m wati_kit validate`/`test` pass as
  real subprocesses against the untouched scaffold (exercising the mock Hub + fixture path end to end)
  and correctly fail with `contract_violation` on a broken tool; uploading the built zip registers a
  `validated` package; malformed/stale zips are rejected.

Deferred from this phase (`TOOL_KIT.md`'s own list): zip signing/provenance, multi-file submissions
(the kit folder can hold anything locally; the submission is still one `server.py`), kit-update
notifications, and running a kit's `validate` against a real Local Runtime Agent instead of the mock Hub.

## Explicitly deferred

| Phase | Work | Prerequisites / risks |
|---|---|---|
| Tool Contract — report integration | Merge an enabled package's `summary`/`data` into `findings`/Smart Report by `finding_key` | Decide how a non-native finding renders in `smart_report`/`build_fallback_answer`. |
| Local Agent executable | Windows Agent service/installer that actually calls the Phase 1 enroll/lease/ack API, signing, update channel, deployment ownership | Agent repository/package is absent. The Phase 1 API has no real caller yet. |
| Authenticated enrollment & routing | Per-user identity on enrollment, and a way for a chat turn to resolve "which agent runs this user's LOCAL tools" | Needs the user/org/role model this repository does not have (same gap `MCP_ARCHITECTURE.md` and the personal-workspace design both flag). |
| Agentic-loop integration | Route LOCAL-permission MCP/Tool dispatch through `RuntimeJob` instead of in-process `stdio.py` | Blocked on the item above — dispatch must know *whose* agent to target. |
| Package authentication & multi-file packages | Real `owner` identity on submission; zip/dependency-bearing packages instead of one Python file | Needs the same user/org/role model, plus a pip-install step and its own sandboxing. |
| Package execution sandbox & canary stage | Resource/network limits on package execution; validate a submission against a real `RuntimeAgent` before fleet-wide enable | Needs at least one real Local Runtime Agent to exist (Phase 1's "Local Agent executable" row) before a canary stage is meaningful. |
| Workspace result integration | Agent-side scoped file handles and artifact upload/return | Define size caps, MIME policy, malware scanning, path grants, ownership and retention. |
| Remote MCP | WATI-managed isolated runtime, Streamable HTTP client, OAuth, egress policy and service discovery | No cluster/VM platform, credentials, SSO, TLS domain, or operational owner found. Do not deploy from this repository alone. |

## Rollback

The Phase 0 slice is additive except for one dependency pin and one FastAPI router include. To disable
MCP, set the bundled record's `enabled` to `false`; native WATI tool lists and tool handlers remain
unchanged. To remove it, remove the router include, the `mcp==2.3.0` dependency and the new
`backend/app/mcp/`, `EXAMPLE_MCP_SERVER/`, tests, and `docs/mcp/`.

The Phase 1 slice is additive only: two new tables and new endpoints inside the existing `/runtime`
router. To remove it, drop the `RuntimeAgent`/`RuntimeJob` models from `core/db.py`, the corresponding
endpoints from `routes_runtime.py`, `backend/app/runtime_agents/`, and its test file.

The Phase 2 slice is additive only: one new table, new endpoints inside the existing `/mcp` router, and
a backward-compatible extension of `registry.py` (identical behavior with no package enabled, which the
full pre-existing test suite already verifies). To remove it, drop `McpPackage` from `core/db.py`, the
package endpoints from `routes_mcp.py`, the `load_enabled_packages()`/`_all_servers()` additions and
the `pkg:`-handling additions in `stdio.py`, `backend/app/mcp/packages.py`, and its test file.

The Phase 4 slice is additive only: two new endpoints on the existing `/mcp` router, `backend/app/mcp/kit.py`,
`backend/app/mcp/kit_template/`, and the `contract.py` fallback-vocabulary change (itself backward
compatible — identical values, just sourced differently when `simulation` is importable). To remove it,
drop the two endpoints, `kit.py`, `kit_template/`, its test file, and the `/mcp-packages` form's kit
button/drop zone; `contract.py`'s `_load_vocab()` can revert to a direct `simulation` import.

No phase changes a database migration or production data.
