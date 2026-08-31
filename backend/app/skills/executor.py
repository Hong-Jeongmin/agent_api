from __future__ import annotations

from typing import Callable

import pandas as pd

from backend.app.core.tracking import register_artifact, track_run
from backend.app.skills.base import SkillResult
from backend.app.tools.base import ToolContext


def execute_skill(ctx: ToolContext, name: str, location: str, fn: Callable[..., SkillResult], **kwargs) -> SkillResult:
    with track_run(
        ctx.session,
        thread_id=ctx.thread_id,
        turn_id=ctx.turn_id,
        step_index=ctx.step_index,
        kind="skill",
        name=name,
        location=location,
        agent=ctx.agent,
        input_data={k: v for k, v in kwargs.items() if not isinstance(v, pd.DataFrame)},
    ) as run:
        result = fn(**kwargs)
        run.set_output_summary(result.summary)
        if result.artifact_name:
            table = None
            if isinstance(result.data, dict):
                for v in result.data.values():
                    if isinstance(v, pd.DataFrame):
                        table = v
                        break
            row_count = len(table) if table is not None else 0
            register_artifact(
                ctx.session,
                thread_id=ctx.thread_id,
                run_id=run.run.id,
                name=result.artifact_name,
                kind="Table" if table is not None else "JSON",
                created_by="Skill",
                created_by_name=name,
                location="LOCAL",
                row_count=row_count,
                preview=result.preview,
            )
    return result
