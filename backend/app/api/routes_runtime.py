"""7.6 Local Runtime 연결 상태. This single-process demo runs Hub and the
Local Runtime together, so we report on this same process/host rather than a
separate WebSocket-connected runtime — the fields match the design doc's
mockup so the future split-process version is a drop-in swap.

Below `/status` are the Runtime Agent enrollment + job-lease endpoints for
that future split-process version — see docs/mcp/LOCAL_AGENT_DESIGN.md. They
live in this same router because "Local Runtime" is the one umbrella concept;
a Runtime Agent is one real, separate instance of it. Not to be confused with
backend/app/agents/registry.py's AgentDef (Core Agent / Test Data Analysis
Agent / Smart Report Agent) — same English word, unrelated concept."""

from __future__ import annotations

import json
import shutil
from datetime import datetime, timezone

import psutil
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session

from backend.app.api.deps import get_db
from backend.app.core.config import get_settings
from backend.app.core.db import RuntimeAgent, RuntimeJob
from backend.app.runtime_agents import manager as runtime_agent_manager
from backend.app.tools.base import TOOL_REGISTRY

router = APIRouter(prefix="/runtime", tags=["runtime"])

APP_VERSION = "0.1.0"
_START_TIME = datetime.now(timezone.utc)


@router.get("/status")
def runtime_status() -> dict:
    settings = get_settings()
    mem = psutil.virtual_memory()
    disk = shutil.disk_usage(settings.simulation_dir)
    local_tools = [name for name, spec in TOOL_REGISTRY.items() if spec.location == "LOCAL"]

    return {
        "runtime_id": settings.local_runtime_id,
        "connected": True,
        "last_connected_at": datetime.now(timezone.utc).isoformat(),
        "started_at": _START_TIME.isoformat(),
        "version": APP_VERSION,
        "memory_available_gb": round(mem.available / (1024**3), 2),
        "memory_total_gb": round(mem.total / (1024**3), 2),
        "memory_used_pct": mem.percent,
        "disk_available_gb": round(disk.free / (1024**3), 2),
        "disk_total_gb": round(disk.total / (1024**3), 2),
        "registered_tool_count": len(local_tools),
        "registered_tools": local_tools,
    }


# --- Runtime Agent enrollment + job lease (skeleton — see module docstring) ---


class EnrollAgentBody(BaseModel):
    owner: str = ""
    hostname: str = ""


class AckJobBody(BaseModel):
    agent_id: str


class CompleteJobBody(BaseModel):
    agent_id: str
    result: dict = {}


class FailJobBody(BaseModel):
    agent_id: str
    error: str = ""


class CreateJobBody(BaseModel):
    agent_id: str
    server_id: str = ""
    tool_name: str
    arguments: dict = {}
    thread_id: str = ""
    run_id: str = ""


def _agent_dict(a: RuntimeAgent) -> dict:
    return {
        "id": a.id, "owner": a.owner, "hostname": a.hostname, "status": a.status,
        "enrolled_at": a.enrolled_at.isoformat(),
        "last_heartbeat_at": a.last_heartbeat_at.isoformat() if a.last_heartbeat_at else None,
    }


def _job_dict(j: RuntimeJob) -> dict:
    return {
        "id": j.id, "agent_id": j.agent_id, "server_id": j.server_id, "tool_name": j.tool_name,
        "arguments": json.loads(j.arguments_json or "{}"), "thread_id": j.thread_id, "run_id": j.run_id,
        "status": j.status, "result": json.loads(j.result_json) if j.result_json else None,
        "error": j.error, "created_at": j.created_at.isoformat(),
        "leased_at": j.leased_at.isoformat() if j.leased_at else None,
        "acked_at": j.acked_at.isoformat() if j.acked_at else None,
        "completed_at": j.completed_at.isoformat() if j.completed_at else None,
    }


@router.post("/agents/enroll")
def enroll_agent(body: EnrollAgentBody, db: Session = Depends(get_db)) -> dict:
    return _agent_dict(runtime_agent_manager.enroll(db, owner=body.owner, hostname=body.hostname))


@router.get("/agents")
def list_agents(db: Session = Depends(get_db)) -> list[dict]:
    return [_agent_dict(a) for a in runtime_agent_manager.list_agents(db)]


@router.post("/agents/{agent_id}/heartbeat")
def agent_heartbeat(agent_id: str, db: Session = Depends(get_db)) -> dict:
    try:
        return _agent_dict(runtime_agent_manager.heartbeat(db, agent_id))
    except ValueError as exc:
        raise HTTPException(404, str(exc)) from exc


@router.post("/agents/{agent_id}/disable")
def disable_agent(agent_id: str, db: Session = Depends(get_db)) -> dict:
    """Admin kill switch — see RuntimeAgent's docstring in core/db.py."""
    try:
        return _agent_dict(runtime_agent_manager.disable(db, agent_id))
    except ValueError as exc:
        raise HTTPException(404, str(exc)) from exc


@router.post("/agents/{agent_id}/enable")
def enable_agent(agent_id: str, db: Session = Depends(get_db)) -> dict:
    try:
        return _agent_dict(runtime_agent_manager.enable(db, agent_id))
    except ValueError as exc:
        raise HTTPException(404, str(exc)) from exc


@router.post("/agents/jobs")
def create_job(body: CreateJobBody, db: Session = Depends(get_db)) -> dict:
    """Diagnostic/admin entry point — dispatches one job to a specific
    enrolled agent. The future agentic-loop integration would call
    runtime_agent_manager.create_job the same way; see
    docs/mcp/LOCAL_AGENT_DESIGN.md."""
    try:
        job = runtime_agent_manager.create_job(
            db, agent_id=body.agent_id, server_id=body.server_id, tool_name=body.tool_name,
            arguments=body.arguments, thread_id=body.thread_id, run_id=body.run_id,
        )
    except ValueError as exc:
        raise HTTPException(404, str(exc)) from exc
    return _job_dict(job)


@router.get("/agents/jobs/lease")
def lease_job(agent_id: str, wait_seconds: float | None = None, db: Session = Depends(get_db)) -> dict | None:
    """Long-poll endpoint the workstation Agent calls in a loop. Returns the
    leased job, or `null` (HTTP 200) if nothing arrived within wait_seconds —
    the Agent is expected to call again immediately."""
    try:
        job = runtime_agent_manager.lease_job(db, agent_id, wait_seconds)
    except ValueError as exc:
        raise HTTPException(404, str(exc)) from exc
    except PermissionError as exc:
        raise HTTPException(403, str(exc)) from exc
    return _job_dict(job) if job else None


@router.post("/agents/jobs/{job_id}/ack")
def ack_job(job_id: str, body: AckJobBody, db: Session = Depends(get_db)) -> dict:
    try:
        return _job_dict(runtime_agent_manager.ack_job(db, job_id, body.agent_id))
    except ValueError as exc:
        raise HTTPException(404, str(exc)) from exc
    except PermissionError as exc:
        raise HTTPException(403, str(exc)) from exc


@router.post("/agents/jobs/{job_id}/complete")
def complete_job(job_id: str, body: CompleteJobBody, db: Session = Depends(get_db)) -> dict:
    try:
        return _job_dict(runtime_agent_manager.complete_job(db, job_id, body.agent_id, body.result))
    except ValueError as exc:
        raise HTTPException(404, str(exc)) from exc
    except PermissionError as exc:
        raise HTTPException(403, str(exc)) from exc


@router.post("/agents/jobs/{job_id}/fail")
def fail_job(job_id: str, body: FailJobBody, db: Session = Depends(get_db)) -> dict:
    try:
        return _job_dict(runtime_agent_manager.fail_job(db, job_id, body.agent_id, body.error))
    except ValueError as exc:
        raise HTTPException(404, str(exc)) from exc
    except PermissionError as exc:
        raise HTTPException(403, str(exc)) from exc


@router.get("/agents/jobs/{job_id}")
def get_job(job_id: str, db: Session = Depends(get_db)) -> dict:
    job = db.get(RuntimeJob, job_id)
    if job is None:
        raise HTTPException(404, "Job not found")
    return _job_dict(job)


@router.get("/agents/jobs/{job_id}/wait")
def wait_for_job(job_id: str, timeout_seconds: float | None = None, db: Session = Depends(get_db)) -> dict:
    """Diagnostic Hub-side wait — blocks until the job reaches a terminal
    state or timeout_seconds elapses. Mirrors execute_tool()'s blocking
    shape; the real integration point is runtime_agent_manager.wait_for_result()."""
    try:
        return _job_dict(runtime_agent_manager.wait_for_result(db, job_id, timeout_seconds))
    except ValueError as exc:
        raise HTTPException(404, str(exc)) from exc
