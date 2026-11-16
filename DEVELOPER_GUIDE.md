# WATI MCP Developer Guide (Local MVP)

## What this MVP runs

The bundled server uses official MCP Python SDK `mcp==2.3.0` and stdio. The current checkout has no Windows Agent executable or Hub-to-Agent communication channel, so this first slice launches only a bundled, code-allowlisted sample subprocess on the Hub machine. It is a protocol and orchestration integration sample, not a mechanism for uploading arbitrary code or executing on a user's PC.

## Develop the example

Install the pinned backend requirements in the existing environment:

```bash
.venv/bin/pip install -r requirements.txt
```

The sample is in `EXAMPLE_MCP_SERVER/server.py`. Add tools with `@mcp.tool()`, typed arguments, and a concise docstring. Tools visible to the current agent must be read-only and safe to call; do not accept command strings, arbitrary paths, or environment overrides. MCP tools currently join the existing yield-analysis loop.

To add another server in this MVP, a reviewer must add its metadata to `backend/app/mcp/registry.json` and a fixed executable mapping in `backend/app/mcp/stdio.py`. The JSON manifest does not accept executable commands. Do not activate a package merely because a developer submitted it.

Submitted packages follow the Tool Contract (`docs/mcp/TOOL_CONTRACT.md`): standard input names shared with the native analysis actions, a `summary`/`data` return shape via `wati_result(...)`, and Lot data read only through the `wati_die/wati_wafers/wati_bins/wati_ontology` helpers that call the Hub's `GET /data/lots/{lot_id}/...` API. The `/mcp-packages` form generates a compliant `server.py` from your tool declarations — fill in the `TODO` bodies only.

Prefer working offline or handing the job to an LLM with project instructions to read? `POST /mcp/packages/kit` (with the same declarations the form takes) returns a `.zip` containing `CLAUDE.md`/`AGENTS.md`, a validator that runs the exact Hub checks against a bundled mock Hub + simulation fixtures, and a submit script — see `docs/mcp/TOOL_KIT.md`. Submit the finished zip with `POST /mcp/packages/submit-kit` or `python -m wati_kit submit --hub ...`; either way only the zip's `manifest.json` and `server.py` are read, so the registered package is identical to a form submission.

For a self-service alternative to hand-editing that JSON file, see `docs/mcp/PACKAGE_SUBMISSION.md`: `POST /mcp/packages/submit` validates a single-file, read-only-only package synchronously (spawns it, calls `tools/list`, checks schemas, optionally runs a declared smoke test) and returns a `validation_log` in the same response — no polling. An admin reviews it with `GET /mcp/packages/{id}` and moves it through `approve`/`enable` (or `reject`); enabling is the entire step that makes it visible to `GET /mcp/tools` and the agentic loop — no code change. `disable` is an immediate kill switch, and enabling a new version automatically rolls back any other enabled version of the same `server_id`.

## Inspect and invoke

Start the API as documented in the root README. Then:

```bash
curl http://127.0.0.1:8000/mcp/servers
curl http://127.0.0.1:8000/mcp/tools
```

For a direct protocol-level check with the official SDK, use `mcp dev EXAMPLE_MCP_SERVER/server.py` if the optional CLI extra is installed, or invoke the Hub discovery endpoint above. In Chat, ask for a LOT yield analysis and then ask the agent to compare the computed yield to a target; the discovered `calculate_yield_delta` tool should appear in that turn's Runs as `mcp_wati_demo_calculate_yield_delta` with location `LOCAL`.

## Adding a production local server

Do not use this Hub-hosted demo path for arbitrary packages. Production Local MCP needs a Windows Agent package that initiates an authenticated outbound Hub connection, verifies a signed/hash-pinned package against an administrator allowlist, launches it with the SDK stdio client, enforces timeout/cancel/resource/workspace boundaries, and returns a structured result. See `docs/mcp/MCP_ARCHITECTURE.md` and `docs/mcp/IMPLEMENTATION_PLAN.md` for the required registry lifecycle and unresolved platform decisions, and `docs/mcp/LOCAL_AGENT_DESIGN.md` for the chosen dispatch transport (long-polling job lease) and the enroll/heartbeat/lease/ack/complete API skeleton already implemented under `/runtime/agents/*` — no Windows executable calls it yet.
