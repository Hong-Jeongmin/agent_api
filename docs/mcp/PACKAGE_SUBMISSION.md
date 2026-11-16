# MCP Package Submission — Developer Self-Service, Admin Review

`IMPLEMENTATION_PLAN.md`'s Phase 0 left "Package registration" fully deferred: "Submit/validate/
discover/approve/enable API and admin UI/CLI... add authenticated user/org/role model first." This
document specifies and implements that pipeline for one thing already true without that model: a
read-only package that an admin can review and flip on/off. It is the developer-facing counterpart to
the reviewed static entry in `backend/app/mcp/registry.json` — that file stays as the hand-reviewed
MVP sample; this is the self-service path alongside it.

## What a developer submits

One manifest + one Python stdio-server file (the same shape as `EXAMPLE_MCP_SERVER/server.py`:
`mcp==2.3.0`, `@mcp.tool()`, `mcp.run(transport="stdio")`):

```json
{
  "server_id": "edge_ring", "version": "1.0.0", "owner": "kim",
  "namespace": "edge_ring", "permission_class": "read_only",
  "description": "wafer edge-ring fail-rate ratio vs. center",
  "source_code": "<the server.py text>",
  "smoke": {"tool": "edge_ring_ratio", "arguments": {"wafer_id": "W01"}, "expect_contains": "fail_pct"}
}
```

`POST /mcp/packages/submit` and the response already carries the outcome — `status` plus a
`validation_log` — so there is no separate "check status" round trip for the common case. The `/mcp-packages`
form does not ask for free-form code first: it collects the metadata and per-tool declarations (name,
Korean description, standard/extra parameters), generates a contract-compliant `server.py` via
`POST /mcp/packages/scaffold` (`TOOL_CONTRACT.md`), and the developer fills in only the `TODO` bodies.
The declarations (`domain_category`, `tools`) are stored in the manifest for the admin review panel.

A developer who wants to work offline, or hand the job to an LLM with a project folder to read
instructions from, can download the same declarations as a `.zip` instead (`POST /mcp/packages/kit`,
`TOOL_KIT.md`) and submit the finished zip back (`POST /mcp/packages/submit-kit`) — the Hub reads only
that zip's `manifest.json` and `server.py`, so the registered package is identical either way. This is the
single most important property for developer experience: validation is synchronous and the manifest's
own `smoke` test means a developer gets the same pass/fail signal locally (by running their script
directly) and from the Hub, with no surprise at submission time.

**Scope limitation**: a submission is exactly one Python file. A package needing multiple files or
non-Python dependencies is out of scope for this skeleton — see "Deferred" below.

## Validation pipeline (synchronous, inside the submit call)

Each step appends one line to `validation_log`; the first failure stops the pipeline and sets a status
matching MCP_ARCHITECTURE.md's observable-failure vocabulary where it defined one:

| Order | Check | Failure status |
|---|---|---|
| 1 | `server_id`/`namespace` match the existing registry's safe-id pattern; `version` non-empty; `(server_id, version)` not already submitted (**versions are immutable** — resubmitting one is rejected, bump the version) | `invalid_manifest` |
| 2 | `permission_class` is `read_only` (the only class allowed until HITL is wired into this path — see below); `description` within the existing size limit | `invalid_manifest` |
| 3 | `namespace` doesn't collide with a static `registry.json` server, or with another package already `approved`/`enabled` under a different `server_id` | `namespace_conflict` |
| 4 | Spawn the script (stdio, bounded timeout) and call `tools/list` | `discovery_failed` |
| 5 | Each discovered tool's `inputSchema` is object-rooted, under the size limit, and has no duplicate name — reusing the exact schema check `registry.to_mcp_tool` already applies to the static servers | `invalid_schema` |
| 6 | If the manifest declared a `smoke` call, run it and check for an error / an expected substring | `smoke_failed` |

| 5b | **Tool Contract — schema** (`TOOL_CONTRACT.md`): standard parameter names carry the standard type; any other parameter is scalar | `contract_violation` |
| 6b | **Tool Contract — output**: the smoke call's result is a JSON object with `summary` + `data`, ≤ 5 `table` rows, valid `confidence` (runs only when a smoke test is declared) | `contract_violation` |

Both contract checks report every finding at once, so one resubmission fixes them all.

Passing all steps sets `status: validated`. The file is written to
`<mcp_packages_dir>/<server_id>/<version>/server.py` and its SHA-256 is pinned at this point — see
"Hash pinning" below for where that is re-checked.

`POST /mcp/packages/{id}/revalidate` re-runs steps 4–6 (plus a hash check first) against the file
already on disk, without touching the manifest/namespace checks — for an admin who wants a fresh check
before approving, or to catch `hash_mismatch` if the file was edited on disk after validation.

## Why this is easy for an admin to review

`GET /mcp/packages/{id}` returns everything needed to decide without re-running anything: the full
`validation_log`, the exact discovered tool schemas (`discovered_tools`), the pinned hash, and the
manifest fields. `GET /mcp/packages?server_id=` lists every submitted version with its status, so an
admin sees the full history of one server's submissions, not just the latest. Approval is one call:

```
POST /mcp/packages/{id}/approve   (requires status == validated)
POST /mcp/packages/{id}/enable    (requires status == approved)
```

**Only one version of a given `server_id` may be `enabled` at a time** — the LLM tool list is
namespaced by server, not by version, so two enabled versions of the same server would collide.
Enabling a version automatically demotes any other enabled version of the same `server_id` back to
`approved` (not disabled or rejected — it is still a good build). This gives rollback for free: to roll
back, enable the earlier version again — a status flip, no redeploy, no re-validation.

`POST /mcp/packages/{id}/disable` is the kill switch: it takes effect on the very next discovery call
(see below), independent of anything else, and demotes to `approved` so re-enabling later needs no
re-validation either.

## Hash pinning, and how enabling actually reaches the agentic loop

This is the part that makes the submission space more than bookkeeping: an `enabled` package is not a
separate thing the agentic loop has to be taught about. `backend/app/mcp/registry.py`'s
`load_enabled_packages()` reads every `enabled` row and represents each as the exact same
`MCPServerSpec` the static `registry.json` servers use, with `entrypoint_key="pkg:<id>"`.
`discover_tools()` and `registry_snapshot()` — which `GET /mcp/servers`, `GET /mcp/tools`, and
`orchestrator/agentic_analysis.py`'s tool loop already called before this change — now iterate the
union of both sources. **No code in the agentic loop changed.** Approving and enabling a package is
the entire integration step; nothing else needs to know a package exists.

Execution goes through `backend/app/mcp/stdio.py`'s `_server_parameters`, extended to resolve a
`pkg:` entrypoint key by looking up the `McpPackage` row, confirming it is still `enabled`, and —
**on every single spawn, not just at validation time** — recomputing the SHA-256 of the file on disk
and comparing it to the hash pinned at validation. A mismatch refuses to run. This is the literal
implementation of MCP_ARCHITECTURE.md's "pinned by immutable version and SHA-256": the hash is not a
one-time gate, it is re-checked at every invocation, so a file edited on disk after approval (by
anyone, by any means) cannot silently run different code than what was reviewed. Each package also
runs with its own storage directory as its working directory (MCP_ARCHITECTURE.md's "package-specific
working directory"), not the repo root the static example uses.

## What is essential here (and why), vs. what is skeleton-deferred

Essential, and implemented:

- **Immutable, hash-pinned versions.** Without this, "approved" means nothing — the file behind an
  approval could change later. Re-checking the hash on every spawn (not just at approval) is what makes
  the pin actually binding rather than a note in a log.
- **Validation that runs the real thing, not just the manifest.** Spawning the script and calling
  `tools/list` (and an optional declared smoke call) catches what a manifest-only check cannot: a script
  that is syntactically fine but crashes on startup, or whose schema the Anthropic tool-calling loop
  would reject.
- **A single source of truth for "what tools exist."** Folding packages into the same
  `discover_tools()`/`registry_snapshot()` the static registry already used means there is exactly one
  place that decides what the model can call — a package cannot become reachable through some other
  path.
- **A reversible kill switch and rollback that need no redeploy.** Disable/re-enable are status flips
  against the Hub's own database; an admin is never blocked on a code change to stop or revert a package.
- **Read-only-only, for now.** `permission_class` is restricted to `read_only` because this path has no
  HITL wiring yet. Allowing `writes_workspace`/`external` here would silently bypass the approval
  workflow sensitive tools already require elsewhere in this codebase (`hitl/policy.py`).

Deferred (tracked in `IMPLEMENTATION_PLAN.md`'s Phase 2 section):

- **Multi-file packages / dependencies.** One Python file only, no `requirements.txt`, no pip install
  step. A package needing a third-party library cannot be submitted through this path yet.
- **Authenticated submission.** `owner` is free text, like `RuntimeAgent.owner` in
  `LOCAL_AGENT_DESIGN.md` — the same missing user/org model blocks real identity here too.
- **Execution sandbox beyond cwd isolation.** Validation and every run spawn a plain subprocess on the
  Hub host with no resource/network limits — adequate for a reviewed sample, not for an arbitrary
  developer's code. `MCP_ARCHITECTURE.md`'s resource-limit and workspace-boundary requirements are not
  enforced here.
- **A canary stage against a real Local Runtime Agent.** `LOCAL_AGENT_DESIGN.md` already notes this is
  natural once real Agents exist. Until then, "enabled" still runs on the Hub host exactly like the
  static example — this submission path does not yet route execution to `RuntimeJob`.
- **Malware/static-analysis scanning of submitted source.** None is performed; validation only checks
  that the declared protocol surface works, not that the implementation is safe beyond the
  `permission_class: read_only` convention.
- **A UI panel.** Admin review here is `GET /mcp/packages` / `GET /mcp/packages/{id}` only.

## Rollback

Additive only: one new table (`mcp_packages`), new endpoints under the existing `/mcp` router, and a
backward-compatible extension of `registry.py`'s `discover_tools()`/`registry_snapshot()` (identical
output when no package is enabled — verified by the full existing test suite passing unchanged). To
remove: drop `McpPackage` from `core/db.py`, the package endpoints from `routes_mcp.py`, the
`load_enabled_packages()`/`_all_servers()` additions in `registry.py` (reverting those two functions to
iterate `load_servers()` directly), the `pkg:`-handling additions in `stdio.py`, `backend/app/mcp/packages.py`,
and its test file. No migration; the static `registry.json` path is untouched throughout.
