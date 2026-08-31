"""Run/Artifact -> API dict serializers. Lives in core (not api/) so the
orchestrator service can attach artifacts to a turn result without importing
from the API layer."""

from __future__ import annotations

import json
from pathlib import Path

from backend.app.core.db import Artifact, Run


def run_dict(r: Run) -> dict:
    return {
        "id": r.id, "thread_id": r.thread_id, "turn_id": r.turn_id, "step_index": r.step_index,
        "kind": r.kind, "name": r.name, "agent": r.agent, "location": r.location, "status": r.status,
        "input": json.loads(r.input_json or "{}"), "output_summary": r.output_summary, "error": r.error,
        "duration_ms": round(r.duration_ms, 1), "started_at": r.started_at.isoformat(),
        "tokens_used": r.tokens_used,
    }


def artifact_dict(a: Artifact) -> dict:
    return {
        "id": a.id, "thread_id": a.thread_id, "run_id": a.run_id, "name": a.name, "kind": a.kind,
        "created_by": a.created_by, "created_by_name": a.created_by_name, "row_count": a.row_count,
        "size_bytes": a.size_bytes, "location": a.location, "preview": json.loads(a.preview_json or "[]"),
        "created_at": a.created_at.isoformat(),
        "has_file": bool(a.path) and Path(a.path).exists(),
        "file_url": f"/artifacts/{a.id}/file" if a.path else None,
    }
