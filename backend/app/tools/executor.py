"""Runs a registered tool inside a tracked Run and auto-registers any
resulting Artifact. HITL approval branching happens in the orchestrator nodes
themselves (via langgraph interrupt()) for the specific risky tools — this
executor is what runs *after* a tool is cleared to execute.
"""

from __future__ import annotations

from backend.app.core.tracking import register_artifact, track_run
from backend.app.tools.base import TOOL_REGISTRY, ToolContext, ToolResult


def execute_tool(ctx: ToolContext, name: str, **params) -> ToolResult:
    spec = TOOL_REGISTRY[name]
    with track_run(
        ctx.session,
        thread_id=ctx.thread_id,
        turn_id=ctx.turn_id,
        step_index=ctx.step_index,
        kind="tool",
        name=name,
        location=spec.location,
        agent=ctx.agent,
        input_data=params,
    ) as run:
        result = spec.fn(ctx, **params)
        run.set_output_summary(result.summary)
        artifact_spec = result.extra.get("artifact_spec")
        if artifact_spec:
            location = "HUB" if spec.location == "HUB" else "LOCAL"
            artifact = register_artifact(
                ctx.session,
                thread_id=ctx.thread_id,
                run_id=run.run.id,
                created_by="Tool",
                created_by_name=name,
                location=artifact_spec.pop("location", location),
                **artifact_spec,
            )
            result.artifact_id = artifact.id
    return result
