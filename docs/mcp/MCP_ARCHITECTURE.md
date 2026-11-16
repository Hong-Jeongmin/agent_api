# WATI Hybrid MCP Architecture

## Decision

Keep the WATI-native tool contract and add an MCP adapter behind the existing LLM tool-list and dispatch points. The first transport is MCP stdio using the official Python SDK pinned to `mcp==2.3.0`; SDK v2 provides `Client(StdioServerParameters(...))`, `list_tools()`, and `call_tool()`. A server process is opened for discovery or invocation and is closed by the SDK context manager. Do not use the removed v1 `FastMCP` import/API in new examples.

The current MVP uses a reviewed local JSON manifest and a code allowlist. The manifest can identify and enable only a previously compiled-in entrypoint; it cannot provide an executable, shell string, path, or environment values. This is intentionally narrower than a general developer registry.

## Target topology

```mermaid
flowchart LR
  UI[WATI Chat UI] --> HUB[Hub API and Agent Orchestrator]
  HUB --> IFACE[Unified Tool Interface]
  IFACE --> NATIVE[WATI Tool Registry]
  IFACE --> ADAPTER[MCP Adapter and Registry]
  ADAPTER --> ROUTER[Execution Router]
  ROUTER -->|Local| CHANNEL[Authenticated outbound Agent channel]
  CHANNEL --> AGENT[Windows Local Runtime]
  AGENT --> CLIENT[Python/TypeScript MCP Client]
  CLIENT -->|stdio| SERVER[Approved package and pinned hash]
  ROUTER -->|Remote, later| MANAGED[WATI Managed Runtime]
  MANAGED -->|Streamable HTTP with TLS/auth| REMOTE[Approved remote MCP server]
  SERVER --> RESULT[Tool result and optional workspace artifact]
  REMOTE --> RESULT
  RESULT --> HUB
```

The Agent channel is a required future component, not an existing repository capability. Windows Agent should initiate an outbound authenticated connection so the Hub never opens a connection into an engineer workstation. The Hub sends a typed invocation containing a registered server/tool identity and validated JSON arguments; it never sends a command, executable path, arbitrary environment, or package source derived from model output.

`LOCAL_AGENT_DESIGN.md` picks the mechanism that carries jobs over that outbound connection (long-polling job lease against the Hub's own database, chosen over a persistent socket or a message broker for this deployment's constraints) and specifies the enroll/heartbeat/lease/ack/complete skeleton implementing it.

## Registry record and states

Keep MCP protocol metadata separate from WATI policy metadata:

| MCP data from `tools/list` | WATI registry policy |
|---|---|
| `name`, `description`, `inputSchema`, optional `outputSchema` and annotations | `server_id`, package/version/hash/signature, namespace, execution target, transport, owner, approval status, enabled flag, allowed users/orgs, timeout, permission class, entrypoint/package reference |

Lifecycle: `submitted -> validated -> discovered -> approved -> enabled -> available`; failures are observable states (`invalid_schema`, `discovery_failed`, `agent_offline`, `disabled`). Only enabled and approved tools enter the model tool list. Calls re-check that the server remains approved/enabled and that the tool still exists. Names exposed to the model use a collision-resistant `mcp_<namespace>_<tool>` form within Anthropic's name limit; the original server ID and tool name remain the execution identity.

The MVP stores one reviewed record in `backend/app/mcp/registry.json`; executable resolution is in `backend/app/mcp/stdio.py`'s allowlist. The GET APIs are diagnostic only. There is no mutation endpoint until authentication and admin authorization exist.

`PACKAGE_SUBMISSION.md` implements the `submitted -> validated -> approved -> enabled` half of this lifecycle for one case that does not require the deferred auth/org model: a self-service, read-only-only, hash-pinned package. It is additive next to the static record above, not a replacement for it, and the mutation endpoints it adds are scoped to that one lifecycle (submit/approve/reject/enable/disable a package) — they do not generalize to authenticated multi-tenant package management.

## Invocation and data flow

1. The Hub discovers the tools of enabled/approved servers with MCP `tools/list`.
2. `inputSchema` is exposed to the current Anthropic tool-calling loop alongside existing WATI analysis tools.
3. The model returns only a namespaced tool name and JSON arguments. WATI maps those to a known server ID and exact MCP tool name; it never interprets model output as a process command.
4. The Local route asks the authenticated Agent to invoke the tool. The Agent's MCP client starts only an approved, hash-verified package with stdio. (MVP limitation: its allowlisted example currently starts on the Hub host because no Agent channel exists.)
5. MCP results are converted to bounded text/structured JSON and returned as the normal tool result. Artifact-producing tools should write only through a scoped workspace interface and return WATI artifact metadata; arbitrary `file://` paths are not trusted.
6. WATI records a normal `Run` with target, timing, status, and redacted metadata. Chat already consumes that Run stream and final response.

Descriptions, annotations, resources, and results from an MCP server are untrusted. Tool descriptions are explicitly framed as untrusted text in the prompt; schemas are size-limited and must have an object root. The model receives no registration secrets. Run input logs contain argument names, not values; summaries contain completion status, not arbitrary result text.

## Security and operations

- Package source must be reviewed, pinned by immutable version and SHA-256, signature-checked, and administrator-approved before installation or enablement.
- Agent process execution uses an exact server allowlist, no shell, a minimal environment, a package-specific working directory, resource limits, per-call timeout, cancellation, and cleanup. Workspace roots are explicit and path traversal is rejected.
- Permissions are evaluated server-side for user and organization. Sensitive writes, deletes, and external transmissions require policy/HITL approval; MCP annotations are hints only.
- Store credentials outside the package and request-specific execution logs. Never put secrets into prompts, tool descriptions, stdout, or error payloads.
- Remote servers use Streamable HTTP over TLS, OAuth/organization identity, strict Origin validation, network egress controls, and a WATI-managed endpoint. MCP's local HTTP security guidance requires localhost binding for local servers and authentication for connections.
- Audit registration, approval changes, discovery versions/schema hashes, invocation actor/target, latency, outcome, and approval decisions. Do not persist secret arguments or raw untrusted output by default.

## Remote runtime decision

Start with isolated per-server containers in a WATI-managed cluster if that platform is already available; otherwise use a small VM/process pool only for a controlled pilot. Containers offer package-level filesystem, network, CPU, memory, and identity boundaries, while requiring an image registry, vulnerability scanning, scheduler, secret injection, and lifecycle operations. Kubernetes is a deployment target, not an assumption: no such infrastructure or credentials are present in this repository. Remote uses Streamable HTTP and reuses the registry and adapter contract; no public arbitrary endpoint is accepted.
