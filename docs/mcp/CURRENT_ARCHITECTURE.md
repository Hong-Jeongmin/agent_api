# WATI Current Architecture and MCP Integration Points

## Evidence from this repository

This checkout contains a FastAPI Hub and a React/Vite UI. It does not contain a Windows Agent executable, a separate Local Runtime service, an Agent connection protocol, user authentication, organization membership, or a secret vault. `backend/app/api/routes_runtime.py` explicitly describes `/runtime/status` as a single-process demo and reports the current Hub host as connected. Treating that endpoint as proof of an Agent channel would be incorrect.

| Concern | Verified implementation |
|---|---|
| Chat entry | `POST /threads/{thread_id}/messages` in `backend/app/api/routes_threads.py` calls `service.start_turn`; the SSE variant in `routes_chat_stream.py` runs the same service in a worker thread and polls committed `Run` rows. |
| Orchestration | `backend/app/orchestrator/graph.py`, `service.py`, and `nodes.py` route requests. Yield analysis with a real LLM reaches `run_agentic_analysis` in `agentic_analysis.py`; offline/failure handling uses `_fixed_yield_pipeline`. |
| LLM tool calls | Anthropic `create_message(..., tools=...)` in `backend/app/llm/client.py`; tool definitions are `ANALYSIS_TOOLS` in `analysis_toolbox.py`; model calls go through `AnalysisToolbox.dispatch`. |
| Native registry | `backend/app/tools/base.py`: `ToolSpec`, `ToolContext`, `ToolResult`, and decorator-populated `TOOL_REGISTRY`. `backend/app/tools/executor.py:execute_tool` wraps execution in a persisted Run and registers artifacts. |
| Error and approval | Native tool exceptions propagate through `execute_tool` and are recorded by `track_run` (`backend/app/core/tracking.py`). Specific high-risk actions branch through LangGraph HITL in `nodes.py` and `backend/app/hitl/`. There is no generic cancellation token or common per-tool timeout today. |
| Workspace and chat | `Artifact` rows in `backend/app/core/db.py` point to files under configured `simulation/local_storage/artifacts`; `routes_artifacts.py` exposes previews/downloads; the turn response serializes artifacts for Chat. `file_tools.py` confines file access to that artifact workspace. |
| Persistence | SQLite models in `backend/app/core/db.py`; `init_db` creates tables and performs simple forward-only column additions. There is no user/org key on Thread, Tool, Artifact, or approval records. |
| Frontend | `frontend/src/App.tsx` defines React Router routes; `ChatPage.tsx`, `RunTimeline.tsx`, `WorkspacePage.tsx`, and `RuntimePage.tsx` implement chat, run, workspace, and demo-runtime views. Vite scripts and dependency versions are in `frontend/package.json` and its lockfile. |
| Windows Agent | No Agent source or packaging/update code is present in this repository. No Hub-to-Agent socket, polling queue, certificate/token authentication, reconnect, or result-return handler was found. |
| Secrets | Backend settings read `.env` through Pydantic Settings in `backend/app/core/config.py`; `.env` is ignored. This is a local development configuration, not an enterprise secret store. |

## Reusable modules

- Preserve `ToolContext`/`ToolResult`, `execute_tool`, `track_run`, `register_artifact`, the existing approval path, and the chat response shape.
- Keep the existing Anthropic tool-calling loop and add an adapter at the tool-list/dispatch boundary; do not rewrite LangGraph or Chat.
- Use the existing SQLite metadata DB for a future durable registry after authentication and migrations are established. The first slice uses a reviewed JSON manifest to avoid an unauthenticated write API and an unrelated schema migration.
- Use `/workspace` artifacts for files returned by future MCP tools. This MVP example returns bounded text and creates no files.

## Confirmed gaps and choices

There is no existing authenticated Agent channel to route local calls through. The MVP therefore validates WATI discovery, schema adaptation, and stdio invocation using a code-allowlisted demo subprocess on the Hub host. That proves MCP protocol integration but does not claim execution on a user's Windows PC. The `LOCAL` Run location keeps the existing WATI vocabulary; the registry and architecture docs identify the demo host boundary explicitly.

No user/org authorization can be enforced because there is no identity model in this checkout. Accordingly, this slice has no public registration or activation mutation endpoint. Adding those endpoints before server-side identity and policy enforcement would create an unsafe execution control plane.
