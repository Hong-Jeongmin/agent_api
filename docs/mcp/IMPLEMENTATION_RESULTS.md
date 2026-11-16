# MCP MVP Implementation Results

## Changed files

- `requirements.txt`: pin official Python MCP SDK `mcp==2.3.0`.
- `backend/app/mcp/registry.json`, `registry.py`, `stdio.py`: reviewed server record, approved/enabled discovery, namespaced JSON Schema conversion, fixed executable allowlist, SDK stdio lifecycle and timeout.
- `backend/app/api/routes_mcp.py`, `backend/app/main.py`: diagnostic `GET /mcp/servers` and `GET /mcp/tools` endpoints.
- `backend/app/orchestrator/agentic_analysis.py`: add discovered MCP tools beside native tools, re-check registration and schema before dispatch, return bounded tool results to the existing model loop, and record redacted `LOCAL` Runs.
- `EXAMPLE_MCP_SERVER/server.py`: read-only yield delta tool.
- `backend/tests/test_mcp.py`, `backend/tests/test_agentic_analysis.py`: SDK stdio discovery/call, invalid argument, disabled registry, API discovery, and same-agent-loop integration coverage.
- `DEVELOPER_GUIDE.md`, `docs/mcp/CURRENT_ARCHITECTURE.md`, `MCP_ARCHITECTURE.md`, `IMPLEMENTATION_PLAN.md`: verified design and developer workflow.

## Acceptance status

| # | Result | Evidence or remaining dependency |
|---|---|---|
| 1 | Pass | Bundled stdio server exposes `calculate_yield_delta`. |
| 2 | Partial | Official SDK stdio Client discovers and calls the server from WATI backend tests. A Windows Agent client is absent. |
| 3 | Pass | `/mcp/servers` and `/mcp/tools` expose the reviewed registry and discovery result. |
| 4 | Pass in the existing agentic loop | Scripted LLM chooses the MCP schema alongside native tools; result returns through the same `tool_result` continuation and WATI Run tracking. A live Anthropic call was not made. |
| 5 | Not implemented | No Windows Agent executable or Hub-Agent channel exists in this repository. The demo subprocess runs on the Hub host. |
| 6 | Partial | Result returns into the orchestrator and final Chat service path; sample creates no Workspace artifact. No Agent result transport exists. |
| 7 | Partial | Disabled server is excluded and cannot start; unknown tools receive the native dispatch error; malformed tool arguments return MCP `isError`. No user/org authorization exists. |
| 8 | Partial | Invalid arguments and disabled servers tested. Timeout is bounded in code and SDK context cleanup is used. Process-crash/restart, Agent disconnect/reconnect, cancellation, and Windows process behavior need the missing Agent/runtime layer and dedicated integration environment. |
| 9 | Partial | Guide documents the reviewed manifest plus allowlist change needed to add another server. No self-service package registration/install exists. |
| 10 | Pass for adding an allowlisted server tool | Adding a function to the example server requires no orchestrator source edit. Adding a new executable server still requires a reviewed fixed allowlist entry. |

## Executed checks

```bash
./.venv/bin/python -m pytest backend/tests/test_mcp.py backend/tests/test_agentic_analysis.py -q
```

Result: `10 passed, 2 warnings`; the warnings are FastAPI startup-event deprecations. This run includes invalid-argument and revalidation-timeout cases.

```bash
./.venv/bin/python -m pytest backend/tests -q
```

Result: `143 passed, 76 warnings`. Warnings are existing FastAPI `on_event` and `datetime.utcnow` deprecations; no MCP test failures.

The full suite's existing `db.delete` test mutates the tracked simulation database. It was clean before the test run, so `simulation/remote_db/yield_db.sqlite` was restored to its original repository contents after verification.

Manual smoke test after starting the API:

```bash
curl http://127.0.0.1:8000/mcp/servers
curl http://127.0.0.1:8000/mcp/tools
```

Then start a yield analysis chat turn and confirm a `mcp_wati_demo_calculate_yield_delta` Run has `location=LOCAL`. The checked-in test exercises this same service/Run path without calling a live LLM.

## Security and deployment limits

The repository has no authentication or user/org authorization, so registry APIs are read-only and must not be expanded into package installation or activation endpoints yet. The only executable mapping is a reviewed source file. The subprocess still runs on the Hub machine, so this MVP must not be used to claim local workstation isolation. Hash/signature validation, Windows Agent enrollment, an authenticated outbound channel, workspace grants, cancellation, OS resource limits, secret injection and Remote runtime operations are future work, not implemented here.

## Phase 1 — Local Agent channel skeleton

Picks and implements the dispatch transport (see `LOCAL_AGENT_DESIGN.md` for the long-poll vs.
persistent-socket vs. broker comparison and decision) that Phase 0 left as "a required future
component, not an existing repository capability."

### Changed files

- `backend/app/core/db.py`: `RuntimeAgent`, `RuntimeJob` models (two new tables in the existing hub
  metadata store; no new database).
- `backend/app/core/config.py`: `runtime_lease_ttl_seconds`, `runtime_job_timeout_seconds`,
  `runtime_poll_wait_default_seconds`/`runtime_poll_wait_max_seconds`, `runtime_poll_interval_seconds`,
  `runtime_agent_heartbeat_stale_seconds`.
- `backend/app/runtime_agents/manager.py` (new): enroll/heartbeat/disable/enable, `create_job`, the
  long-poll `lease_job` (with lease-expiry reclaim), `ack_job`/`complete_job`/`fail_job`, and the
  Hub-side blocking `wait_for_result` (with execution-timeout reclaim).
- `backend/app/api/routes_runtime.py`: adds `POST /runtime/agents/enroll`, `GET /runtime/agents`,
  `POST /runtime/agents/{id}/heartbeat`, `POST /runtime/agents/{id}/disable`/`enable`,
  `POST /runtime/agents/jobs`, `GET /runtime/agents/jobs/lease`, `POST .../{id}/ack`, `.../complete`,
  `.../fail`, `GET .../{id}`, `GET .../{id}/wait` — to the existing `/runtime` router, no new router or
  `main.py` change.
- `backend/tests/test_runtime_agents.py` (new): enroll/heartbeat, the full lease→ack→complete round
  trip through the HTTP API, lease returning `null` when nothing is pending, unknown-agent 404s, the
  disabled-agent kill switch (403 on lease), rejecting `complete` from the wrong agent, a job timing out
  when never completed, and lease-expiry reclaim back to `pending`.
- `docs/mcp/LOCAL_AGENT_DESIGN.md` (new), `MCP_ARCHITECTURE.md`, `IMPLEMENTATION_PLAN.md`,
  `DEVELOPER_GUIDE.md`, `CLAUDE.md`: design and pointers.

### Status

Implemented and tested: enrollment, heartbeat with stale→offline inference, the admin kill switch,
job create/lease/ack/complete/fail through the HTTP API, lease-expiry reclaim, and execution-timeout
reclaim. Not implemented (see `LOCAL_AGENT_DESIGN.md`'s "What is implemented now vs. deferred"): a real
Windows Agent executable (nothing but tests/manual calls exercises this API), authenticated enrollment,
routing a chat turn's LOCAL-permission tool dispatch through `RuntimeJob` instead of in-process
`stdio.py`, package sandboxing/signing on the Agent side, a canary validation stage, and a UI panel.

### Executed checks

```bash
.venv/bin/python -m pytest backend/tests/test_runtime_agents.py -v
```

Result: `10 passed, 2 warnings` (the warnings are the pre-existing FastAPI `on_event` deprecations).

```bash
.venv/bin/python -m pytest backend/tests -q
```

Result: `153 passed, 76 warnings` (143 pre-existing + 10 new; no regressions). `git status` on
`simulation/remote_db/yield_db.sqlite` was clean before and after this run.

## Phase 2 — Package submission skeleton

Implements the `submitted -> validated -> approved -> enabled` lifecycle "Package registration" in
Phase 0/1's deferred table flagged as needing an auth/org model first — scoped here to the one case
that doesn't: a self-service, read-only-only, hash-pinned single-file package. See
`PACKAGE_SUBMISSION.md` for the design and what remains deferred.

### Changed files

- `backend/app/core/db.py`: `McpPackage` model (one new table).
- `backend/app/core/config.py`: `mcp_packages_dir`, `mcp_validation_timeout_seconds`, `mcp_max_source_chars`.
- `backend/app/mcp/stdio.py`: `_resolve_package_entrypoint` (hash re-check on every spawn, package-own
  working directory), and path-based `list_tools_at_path`/`call_tool_at_path` used only during
  validation, before a package has any registry entry at all.
- `backend/app/mcp/registry.py`: `load_enabled_packages()` + `_all_servers()`; `discover_tools()` and
  `registry_snapshot()` now iterate the merged list instead of `load_servers()` alone (identical output
  with no package enabled).
- `backend/app/mcp/packages.py` (new): the full validation pipeline (`submit_package`,
  `revalidate_package`) and admin state transitions (`approve_package`, `reject_package`,
  `enable_package` with single-active-version demotion, `disable_package`).
- `backend/app/api/routes_mcp.py`: adds `POST /mcp/packages/submit`, `GET /mcp/packages`,
  `GET /mcp/packages/{id}`, `POST .../revalidate`, `.../approve`, `.../reject`, `.../enable`,
  `.../disable` to the existing `/mcp` router.
- `backend/tests/test_mcp_packages.py` (new): submission success, duplicate-version rejection,
  disallowed permission class, namespace collision with the static registry, a crashing submission
  failing discovery, smoke-test pass/fail, the full approve→enable→visible-in-`discover_tools()` round
  trip, enable requiring `approved` status, single-active-version demotion on a new enable, disable
  removing a package from discovery, reject recording a reason, 404s, and hash-mismatch detection on
  revalidation after an on-disk edit.
- `docs/mcp/PACKAGE_SUBMISSION.md` (new), `MCP_ARCHITECTURE.md`, `IMPLEMENTATION_PLAN.md`,
  `DEVELOPER_GUIDE.md`, `CLAUDE.md`: design and pointers.

### Status

Implemented and tested: the full validation pipeline (manifest, namespace collision, spawn+discovery,
schema check, optional smoke test), admin approve/reject/enable/disable, single-active-version
rollback, the kill switch, hash re-verification on every spawn (not only at approval), and — the
integration point that matters — an enabled package becoming visible to the exact same
`discover_tools()`/`registry_snapshot()` the agentic loop and `GET /mcp/servers`/`/mcp/tools` already
used, with zero changes to `orchestrator/agentic_analysis.py`. Not implemented (see
`PACKAGE_SUBMISSION.md`): multi-file/dependency packages, authenticated `owner` identity, an execution
sandbox beyond a per-package working directory, a canary validation stage against a real
`RuntimeAgent`, malware/static-analysis scanning, and a UI panel.

### Executed checks

```bash
.venv/bin/python -m pytest backend/tests/test_mcp_packages.py -v
```

Result: `13 passed, 2 warnings` (the warnings are the pre-existing FastAPI `on_event` deprecations).

```bash
.venv/bin/python -m pytest backend/tests -q
```

Result: `166 passed, 76 warnings` (153 pre-existing + 13 new; no regressions). Every test that submits
a package monkeypatches `mcp_packages_dir` to a pytest `tmp_path`, so no test writes under the repo's
real `backend/mcp_packages/`. `git status` on `simulation/remote_db/yield_db.sqlite` was restored to
clean after this run (the pre-existing, unrelated `db.delete` test mutates it; see Phase 1's note).

## Phase 3 — Tool Contract (common submission form)

Makes the Phase 2 submission path domain-shaped: every package shares the input vocabulary the native
analysis actions use, the `summary`/`data` output shape, and one way to read Lot data. See
`TOOL_CONTRACT.md`.

### Changed files

- `backend/app/mcp/contract.py` (new): `STANDARD_PARAMS`, `DOMAIN_CATEGORIES`, output schema constants,
  `contract_descriptor`, `render_scaffold`, `check_schema_contract`, `check_output_contract`.
- `backend/app/mcp/packages.py`: validation steps 5b/6b (`contract_violation`), `manifest_extra`
  (`domain_category`, `tools`) stored in `manifest_json`.
- `backend/app/api/routes_mcp.py`: `GET /mcp/packages/contract`, `POST /mcp/packages/scaffold`;
  `submit` accepts `domain_category`/`tools`; package dicts expose them as `domain_category`/`declared_tools`.
- `backend/app/api/routes_data.py`: `GET /data/lots/{lot_id}/die?wafer_id=` (lot-prefixed or short wafer id),
  `/wafers`, `/bins`; `backend/app/tools/yield_db_tools.py::read_lot_tables` keeps the SQL in the tool module.
- `backend/app/mcp/stdio.py`: `_spawn_env` — minimal inherited env + `WATI_HUB_URL` from
  `Settings.hub_public_url` (`core/config.py`, `.env.example`) on every spawn, validation included.
- `backend/app/core/db.py`: `McpPackage` docstring (new failure state, manifest contents).
- Frontend: `api/types.ts`, `api/hooks.ts` (`useMcpContract`, `useScaffoldMcpPackage`),
  `components/mcp/ToolDeclEditor.tsx` (new), `PackageSubmitPanel.tsx` (four-section form),
  `PackageDetailPanel.tsx` (category, declared tools), `PackageStatusBadge.tsx` (`contract_violation`).
- Tests: `backend/tests/test_mcp_contract.py` (new, 8), `test_data_routes.py` (+3), `test_mcp_packages.py`
  (sample source updated to the contract shape).
- Docs: `TOOL_CONTRACT.md` (new), `PACKAGE_SUBMISSION.md`, `IMPLEMENTATION_PLAN.md`, `DEVELOPER_GUIDE.md`,
  `CLAUDE.md`.

### Executed checks

```bash
.venv/bin/python -m pytest backend/tests -q
```

Result: `177 passed, 76 warnings` (166 pre-existing + 11 new; no regressions). `yield_db.sqlite` restored
after the run as before; no `backend/mcp_packages/` created by tests.

```bash
cd frontend && npm run build && npm run lint
```

Result: build passes; lint warnings only of the pre-existing `only-export-components` kind.

Live end-to-end (isolated Hub on port 8765 with `HUB_DB_PATH`/`MCP_PACKAGES_DIR` pointed at a temp dir and
`HUB_PUBLIC_URL=http://127.0.0.1:8765`): `POST /mcp/packages/scaffold` for `edge_ring_ratio(lot_id,
wafer_id?, r_min?)` → TODO body filled with an edge-vs-center fail-rate computation on `wati_die(lot_id,
wafer_id)` → `POST /mcp/packages/submit` with smoke `{lot_id: ABC123, wafer_id: ABC123_W01}` →
`validated` with log lines `smoke: ok`, `contract(schema): ok`, `contract(output): ok` → approve → enable →
`GET /mcp/tools` lists `mcp_edge_ring_edge_ring_ratio` beside the static example. This exercises the
subprocess reading Lot data through `WATI_HUB_URL` → `/data/lots/...`, which the unit tests cannot (no live
server under `TestClient`).

## Phase 4 — Developer kit (.zip)

Lets the submission in Phase 2/3 happen offline, with an LLM driving `server.py`'s implementation from a
project folder instead of the web form's textarea. See `TOOL_KIT.md`.

### Changed files

- `backend/app/mcp/contract.py`: `_load_vocab()` — imports `simulation.generator.catalog` when available,
  falls back to a bundled `contract_data.json` snapshot otherwise (so this exact file can be vendored
  into a kit with no `simulation/` on its path); adds `KIT_VERSION` and `example_arguments(...)`.
- `backend/app/mcp/kit_template/` (new): the kit's static contents — `CLAUDE.md`/`AGENTS.md`,
  `README.md`, `requirements.txt`, `wati_kit/{__init__,__main__,validate,mock_hub,submit}.py`,
  `tests/{conftest,test_tool}.py`.
- `backend/app/mcp/kit.py` (new): `build_kit(...)` (template files + generated `server.py`/`manifest.json`
  + live fixture data from the simulation Lot `ABC123` as an in-memory zip) and
  `read_kit_submission(...)` (reads only `manifest.json`/`server.py` back out, 2 MB cap each, no
  extraction to disk, `contract_version` compatibility check).
- `backend/app/api/routes_mcp.py`: `POST /mcp/packages/kit` (download), `POST /mcp/packages/submit-kit`
  (upload — a deliberately sync `def`; an `async def` route runs on the main event loop, where
  `stdio.py`'s synchronous `asyncio.run()` calls raise "cannot be called from a running event loop").
- Frontend: `api/client.ts` (`apiPostBlob`), `api/types.ts`/`api/hooks.ts` (`useDownloadMcpKit`,
  `useSubmitMcpKit`), `PackageSubmitPanel.tsx` (kit-download button, zip drop zone/file picker).
- Tests: `backend/tests/test_mcp_kit.py` (new, 8) — kit contents and byte-identical vendored contract;
  the vendored contract imports with no `simulation` on the path; `python -m wati_kit validate`/`test`
  run as real subprocesses and pass on the untouched scaffold (exercising the mock Hub + parquet fixture
  end to end) and correctly report `contract_violation` on a broken tool; uploading the built zip
  registers a `validated` package; malformed/stale zips are rejected.
- Docs: `TOOL_KIT.md` (new), `TOOL_CONTRACT.md`, `PACKAGE_SUBMISSION.md`, `IMPLEMENTATION_PLAN.md`,
  `DEVELOPER_GUIDE.md`, `CLAUDE.md`.

### Bugs found and fixed during this phase

- `submit-kit` was first written as `async def` to `await file.read()`. Under `TestClient` this failed
  with `RuntimeError: asyncio.run() cannot be called from a running event loop` once execution reached
  `stdio.py`'s MCP spawn, because an async route runs on the main event loop rather than in FastAPI's
  thread pool. Fixed by making the route a sync `def` and reading the upload via
  `UploadFile.file.read()` (the underlying sync `SpooledTemporaryFile`).
- A test asserting `contract_violation` on a broken tool initially expected the wrong failure state: the
  manifest's default smoke `expect_contains` is `"summary"`, so a reply missing that substring fails
  earlier as `smoke_failed` — matching the Hub's own `packages.py` order of checks (smoke before output
  contract). Fixed the test's broken-tool fixture to keep `"summary"` in its reply while still violating
  the output contract (missing `data`, invalid `confidence`), which is what actually reaches
  `contract_violation` on both the kit's validator and the Hub.

### Executed checks

```bash
.venv/bin/python -m pytest backend/tests/test_mcp_kit.py -v
```

Result: `8 passed, 2 warnings` (pre-existing FastAPI `on_event` deprecations).

```bash
.venv/bin/python -m pytest backend/tests -q
```

Result: `185 passed, 76 warnings` (177 pre-existing + 8 new; no regressions). `yield_db.sqlite` restored
after the run.

```bash
cd frontend && npm run build && npm run lint
```

Result: build passes; lint warnings only of the pre-existing `only-export-components` kind (now also on
the two new mcp component files that export a shared constant alongside their component, same pattern
already present elsewhere in this codebase).

Live end-to-end against a real (non-mock) Hub on an isolated port/DB/package-dir: `POST
/mcp/packages/kit` over HTTP → unzipped a genuine 1.5 MB kit → `python -m wati_kit validate` passed on
the **untouched** scaffold (confirms a developer's first run succeeds before they write anything) →
filled the `edge_ring_ratio` TODO with a real edge-vs-center fail-rate computation → `validate` passed
again → `python -m wati_kit test` passed → `python -m wati_kit submit --hub http://127.0.0.1:8767`
registered a `validated` package against the **real** Hub (not the kit's mock) → approved and enabled
via the HTTP API → `GET /mcp/tools` returned `['mcp_wati_demo_calculate_yield_delta',
'mcp_edge_ring_edge_ring_ratio']`. This is the complete path the feature request asked for: a zip handed
to a developer, built/validated independent of the Hub, submitted, and live in the agentic loop's tool
list with no manual registration step.
