"""Helpers that every tool/skill/LLM node uses to record a Run and, when it
produces data, an Artifact — this is what powers the Run Inspector (7.2) and
Workspace (7.3) screens later.
"""

from __future__ import annotations

import json
import time
from contextlib import contextmanager
from dataclasses import dataclass, field
from typing import Any, Iterator

from sqlalchemy.orm import Session

from backend.app.core.db import AnalysisCase, Artifact, Run


@dataclass
class RunHandle:
    run: Run
    session: Session
    _output_summary: str = ""
    _error: str = ""

    def set_output_summary(self, text: str) -> None:
        self._output_summary = text

    def record_llm_usage(self, llm) -> None:
        """Copy the client's last-call token counts onto this Run (input/output
        split + prompt-cache reads) — the raw material for cost metrics."""
        self.run.input_tokens = int(getattr(llm, "last_input_tokens", 0) or 0)
        self.run.output_tokens = int(getattr(llm, "last_output_tokens", 0) or 0)
        self.run.cache_read_tokens = int(getattr(llm, "last_cache_read_tokens", 0) or 0)
        self.run.tokens_used = int(getattr(llm, "last_tokens_used", 0) or 0) or (self.run.input_tokens + self.run.output_tokens)

    def fail(self, message: str) -> None:
        self._error = message


@contextmanager
def track_run(
    session: Session,
    *,
    thread_id: str,
    turn_id: str,
    step_index: int,
    kind: str,
    name: str,
    location: str,
    agent: str = "",
    input_data: dict[str, Any] | None = None,
) -> Iterator[RunHandle]:
    run = Run(
        thread_id=thread_id,
        turn_id=turn_id,
        step_index=step_index,
        kind=kind,
        name=name,
        agent=agent,
        location=location,
        status="running",
        input_json=json.dumps(input_data or {}, default=str, ensure_ascii=False),
    )
    session.add(run)
    session.commit()

    handle = RunHandle(run=run, session=session)
    start = time.perf_counter()
    try:
        yield handle
    except Exception as exc:  # noqa: BLE001 - we want to record and re-raise
        handle.fail(str(exc))
        raise
    finally:
        run.duration_ms = (time.perf_counter() - start) * 1000
        run.status = "error" if handle._error else "success"
        run.error = handle._error
        run.output_summary = handle._output_summary
        session.commit()


def register_artifact(
    session: Session,
    *,
    thread_id: str,
    run_id: str,
    name: str,
    kind: str,
    created_by: str,
    created_by_name: str,
    location: str,
    row_count: int = 0,
    size_bytes: int = 0,
    path: str = "",
    preview: list[dict] | None = None,
) -> Artifact:
    artifact = Artifact(
        thread_id=thread_id,
        run_id=run_id,
        name=name,
        kind=kind,
        created_by=created_by,
        created_by_name=created_by_name,
        location=location,
        row_count=row_count,
        size_bytes=size_bytes,
        path=path,
        preview_json=json.dumps(preview or [], default=str, ensure_ascii=False),
    )
    session.add(artifact)
    session.commit()
    return artifact


def record_case(
    session: Session,
    *,
    thread_id: str,
    run_id: str,
    lot_id: str,
    top_bin_no: int,
    bin_name: str = "",
    signature_test_name: str | None = None,
    category_major: str | None = None,
    category_minor: str | None = None,
    pattern: str | None = None,
    yield_pct: float = 0.0,
    root_cause_summary: str = "",
) -> AnalysisCase:
    """자동 기록용 case-log 헬퍼 — 사용자가 직접 호출하는 @tool이 아니라, 분석 파이프라인이
    완료될 때마다 orchestrator 노드가 호출하는 일반 함수. register_artifact와 같은 패턴."""
    case = AnalysisCase(
        thread_id=thread_id,
        run_id=run_id,
        lot_id=lot_id,
        top_bin_no=top_bin_no,
        bin_name=bin_name,
        signature_test_name=signature_test_name or "",
        category_major=category_major or "",
        category_minor=category_minor or "",
        pattern=pattern or "",
        yield_pct=yield_pct,
        root_cause_summary=root_cause_summary,
    )
    session.add(case)
    session.commit()
    return case
