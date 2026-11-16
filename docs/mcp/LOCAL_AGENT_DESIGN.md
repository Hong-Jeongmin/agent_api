# Local Runtime Agent — Dispatch Channel Design

`MCP_ARCHITECTURE.md` fixes one constraint and leaves one open: the Windows Agent must initiate an
outbound authenticated connection (Hub never opens a connection into an engineer workstation), but it
does not pick *how* that connection carries jobs. This document picks that mechanism and specifies the
skeleton that implements it. It does not replace `MCP_ARCHITECTURE.md`'s registry lifecycle, security
rules, or remote-runtime decision — it only fills the "Agent channel" box in that document's topology
diagram.

Terminology note: "Agent" is already used in this codebase for a different thing —
`backend/app/agents/registry.py`'s `AgentDef` (Core Agent / Test Data Analysis Agent / Smart Report
Agent), the execution-boundary concept from design doc 5.2/7.4. This document's "Runtime Agent" is
unrelated: it is the workstation process from design doc 7.6 "Local Runtime" that this project's MVP
currently simulates by running Hub and Local Runtime in the same process (see `routes_runtime.py`'s
module docstring). Code names this `RuntimeAgent` / `RuntimeJob` to avoid colliding with `AgentDef`.

## Decision: long-polling job lease, not a persistent socket or a broker

Three ways to carry a job over the Agent's outbound connection were compared:

| | Long-polling (HTTPS) | Persistent socket (WebSocket/gRPC stream) | Message broker (SQS/RabbitMQ-style) |
|---|---|---|---|
| Survives corporate proxies/firewalls | Yes — plain HTTPS request/response | Often killed by idle-connection timeouts; needs reconnect/backoff | Yes, if tunneled over HTTPS, but adds a standing service |
| Dispatch latency | One poll interval (seconds) | Near-immediate | Comparable to polling unless long-held consumers |
| New infrastructure required | None — reuses `hub.sqlite` | None (library only), but Hub must hold many open connections (sticky, harder to scale) | A broker service — this repository has none, and `MCP_ARCHITECTURE.md`'s Remote Runtime section already notes no cluster/VM platform exists here |
| Agent offline handling | Next poll picks the job up | Needs an explicit queue behind the socket anyway | Durable by construction |
| Implementation/debugging cost | Lowest — same shape as `execute_tool`'s synchronous wait | State machine for reconnect, heartbeat, resumption | Operational burden (broker to run, secure, monitor) |

**Chosen: long-polling, backed by a job table in the existing hub metadata store.** Reasons:

1. The agentic analysis loop already runs 50–75s per turn; a few seconds of poll-interval latency per
   LOCAL tool call is not observable against that budget. The latency advantage of a persistent socket
   buys nothing here.
2. This repository has no message broker, no Kubernetes/VM cluster, and `MCP_ARCHITECTURE.md`'s Remote
   Runtime section is explicit that such infrastructure must not be assumed. Long-polling needs none of it.
3. It reuses the exact "write a row, poll/wait for it to reach a terminal status" shape `execute_tool`
   already uses for in-process tools, so the Hub-side call site stays a synchronous wait — Run tracking,
   HITL, and Chat's SSE stream are unaffected by swapping what's on the other end of that wait.

If dispatch latency or Hub connection-count ever becomes the bottleneck, upgrade the *transport* to a
persistent socket while keeping the same job states and API shape — the queue semantics do not change,
only how "a job exists for you" is pushed instead of polled.

## Job and Agent lifecycle

```
RuntimeAgent: enrolled -> online -> offline (heartbeat timeout) -> online (heartbeat resumes)
                                  -> disabled (admin kill switch, overrides everything)

RuntimeJob:   pending -> leased -> acked -> completed
                 ^          |        |         \-> failed
                 |          v        v
                 +---(lease expires, no ack)
                            acked ---(no result within job timeout)---> timeout
```

- **pending**: created by the Hub, targeted at one `agent_id`.
- **leased**: an Agent's long-poll picked it up; a lease TTL starts. If the Agent never acks before the
  lease expires (crash, lost response), the job reverts to `pending` so a reconnect can pick it up again
  — the same visibility-timeout pattern a message queue uses, implemented as a reclaim check run on every
  lease attempt.
- **acked**: the Agent confirmed it started running the tool. A job timeout (separate from the lease TTL)
  bounds how long the Hub-side waiter blocks before giving up on a hung/crashed execution.
- **completed / failed**: terminal, carries the result or error back to the Hub-side waiter.
- **timeout / agent_offline**: terminal failure states the Hub-side waiter can reach on its own, without
  the Agent ever responding again.
- **disabled** (Agent only): the kill switch from `MCP_ARCHITECTURE.md`'s security section — must take
  effect immediately and without the validation pipeline, by refusing new leases. It does not touch
  already-leased/acked jobs; those still resolve through their own timeout.

## API skeleton (added to `routes_runtime.py`, under the existing `/runtime` prefix)

Extending `/runtime` rather than adding a new router keeps "Local Runtime" as the one umbrella concept —
7.6's screen already documents the simulated single-process runtime; these endpoints are what a real,
separate Runtime Agent process calls once it exists.

| Method & path | Caller | Purpose |
|---|---|---|
| `POST /runtime/agents/enroll` | Agent | Register a workstation; returns an `agent_id`. No signing/token yet — see Deferred. |
| `POST /runtime/agents/{id}/heartbeat` | Agent | Keep-alive; also flips stale agents elsewhere to `offline`. |
| `GET /runtime/agents` | Admin UI | Diagnostic list — status, owner, hostname, last heartbeat. |
| `POST /runtime/agents/jobs` | Hub (future: the analysis loop's LOCAL-permission dispatch) / Admin (manual test) | Create a job targeted at one agent. |
| `GET /runtime/agents/jobs/lease?agent_id=&wait_seconds=` | Agent | Long-poll for the next pending job; `null` if none arrived within `wait_seconds`. |
| `POST /runtime/agents/jobs/{id}/ack` | Agent | Confirm it started the job. |
| `POST /runtime/agents/jobs/{id}/complete` / `/fail` | Agent | Report the result. |
| `GET /runtime/agents/jobs/{id}` | Diagnostic | Read current job state. |
| `GET /runtime/agents/jobs/{id}/wait?timeout_seconds=` | Diagnostic (stand-in for the Hub-side waiter) | Blocks until the job is terminal; mirrors `execute_tool`'s synchronous shape. |

## What is implemented now vs. deferred

This skeleton gives the Hub a working enroll → lease → ack → complete/fail round trip against its own
database, with a reclaim-on-expiry lease and a kill switch, and tests exercising all of it. It does
**not** implement:

- An actual Windows Agent executable/installer. Nothing today calls `lease`/`ack`/`complete` except tests
  and manual `curl`.
- Authenticated enrollment (signed tokens, per-user identity) — `enroll` accepts a free-text `owner`.
  Needs the user/org model `MCP_ARCHITECTURE.md` and the platform's personal-workspace design both already
  flag as absent.
- Wiring `RuntimeJob` dispatch into `orchestrator/agentic_analysis.py`'s tool loop. A LOCAL-permission
  MCP/Tool call still runs in-process today (`stdio.py`); routing it to a specific engineer's Runtime Agent
  needs the same identity model (which agent does this user's turn target?) as the item above.
- Per-package execution sandbox (venv/resource limits) on the Agent side, and hash/signature-pinned
  package distribution to it — `MCP_ARCHITECTURE.md`'s security section already specifies these; the Agent
  to enforce them does not exist yet.
- A canary validation stage (run a submitted package's smoke test against one admin-controlled Agent
  before `approved` fans out to all engineers' agents) — natural once real Agents exist; premature while
  there is exactly one simulated Local Runtime.
- A UI panel. Admin visibility here is `GET /runtime/agents` only.

## Rollback

Additive only: two new tables (`runtime_agents`, `runtime_jobs`) and new endpoints inside the existing
`/runtime` router. No existing endpoint, model, or test changes behavior. To remove, drop the two model
classes from `core/db.py`, the endpoints from `routes_runtime.py`, the `backend/app/runtime_agents/`
package, and `backend/tests/test_runtime_agents.py` — no migration needed, matching the rest of this
repository's "no database migration" rollback story.
