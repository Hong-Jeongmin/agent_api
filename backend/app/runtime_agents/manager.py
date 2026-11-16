"""Enroll/heartbeat Runtime Agents and run the long-polling job-lease queue
(docs/mcp/LOCAL_AGENT_DESIGN.md). Everything here operates on the existing
hub metadata store (`RuntimeAgent`/`RuntimeJob` in core/db.py) — no new
database, no background scheduler. The poll/wait loops below run inside a
normal synchronous FastAPI request handler (uvicorn runs sync `def` routes
in a thread pool), the same way a slow in-process Tool call blocks today.

Not yet wired to anything that creates jobs automatically — `create_job` is
called today only by the diagnostic `POST /runtime/agents/jobs` endpoint and
by tests. The future call site is the agentic analysis loop's LOCAL-permission
tool dispatch, once a chat turn can resolve which engineer's Runtime Agent it
targets (needs the user/org model this repository does not have yet)."""

from __future__ import annotations

import json
import time
from datetime import datetime, timedelta, timezone

from sqlalchemy.orm import Session

from backend.app.core.config import get_settings
from backend.app.core.db import RuntimeAgent, RuntimeJob

_TERMINAL_JOB_STATUSES = {"completed", "failed", "timeout", "agent_offline"}


def _now() -> datetime:
    return datetime.now(timezone.utc)


# --- Agent enrollment / heartbeat ------------------------------------------


def enroll(session: Session, *, owner: str, hostname: str) -> RuntimeAgent:
    agent = RuntimeAgent(owner=owner, hostname=hostname, status="enrolled", last_heartbeat_at=_now())
    session.add(agent)
    session.commit()
    return agent


def heartbeat(session: Session, agent_id: str) -> RuntimeAgent:
    agent = session.get(RuntimeAgent, agent_id)
    if agent is None:
        raise ValueError(f"No such runtime agent: {agent_id}")
    if agent.status != "disabled":
        agent.status = "online"
    agent.last_heartbeat_at = _now()
    session.commit()
    mark_stale_agents_offline(session)
    return agent


def mark_stale_agents_offline(session: Session) -> int:
    """An agent that stops heartbeating (closed laptop, network drop, crash)
    is not explicitly told anything — it is simply inferred offline once its
    last heartbeat is older than the stale window. Called opportunistically
    from heartbeat/list rather than a background scheduler, consistent with
    this repository's existing check_alerts.py-style manual scheduling."""
    settings = get_settings()
    cutoff = _now() - timedelta(seconds=settings.runtime_agent_heartbeat_stale_seconds)
    stale = (
        session.query(RuntimeAgent)
        .filter(RuntimeAgent.status == "online", RuntimeAgent.last_heartbeat_at < cutoff)
        .all()
    )
    for agent in stale:
        agent.status = "offline"
    if stale:
        session.commit()
    return len(stale)


def disable(session: Session, agent_id: str) -> RuntimeAgent:
    """Admin kill switch — takes effect immediately on the next lease
    attempt, independent of any validation/approval pipeline. Does not
    cancel a job already leased/acked; that still resolves through its own
    lease/execution timeout."""
    agent = session.get(RuntimeAgent, agent_id)
    if agent is None:
        raise ValueError(f"No such runtime agent: {agent_id}")
    agent.status = "disabled"
    session.commit()
    return agent


def enable(session: Session, agent_id: str) -> RuntimeAgent:
    agent = session.get(RuntimeAgent, agent_id)
    if agent is None:
        raise ValueError(f"No such runtime agent: {agent_id}")
    agent.status = "online"
    agent.last_heartbeat_at = _now()
    session.commit()
    return agent


def list_agents(session: Session) -> list[RuntimeAgent]:
    mark_stale_agents_offline(session)
    return session.query(RuntimeAgent).order_by(RuntimeAgent.enrolled_at.desc()).all()


# --- Job lifecycle -----------------------------------------------------------


def create_job(
    session: Session, *, agent_id: str, server_id: str, tool_name: str, arguments: dict,
    thread_id: str = "", run_id: str = "",
) -> RuntimeJob:
    agent = session.get(RuntimeAgent, agent_id)
    if agent is None:
        raise ValueError(f"No such runtime agent: {agent_id}")
    job = RuntimeJob(
        agent_id=agent_id, server_id=server_id, tool_name=tool_name,
        arguments_json=json.dumps(arguments, default=str, ensure_ascii=False),
        thread_id=thread_id, run_id=run_id, status="pending",
    )
    session.add(job)
    session.commit()
    return job


def _reclaim_expired_leases(session: Session) -> None:
    """A job the agent leased but never ack'd within the lease TTL goes back
    to `pending` so a reconnect (same agent, or a future re-lease) can pick
    it up — a message-queue visibility-timeout reclaim, run on every lease
    attempt rather than on a timer."""
    now = _now()
    expired = (
        session.query(RuntimeJob)
        .filter(RuntimeJob.status == "leased", RuntimeJob.lease_expires_at < now)
        .all()
    )
    for job in expired:
        job.status = "pending"
        job.leased_at = None
        job.lease_expires_at = None
    if expired:
        session.commit()


def _reclaim_timed_out_jobs(session: Session) -> None:
    """A job the agent ack'd (started running) but never completed within
    the execution timeout is given up on, so a Hub-side waiter never blocks
    forever on a crashed/hung Tool process."""
    settings = get_settings()
    cutoff = _now() - timedelta(seconds=settings.runtime_job_timeout_seconds)
    timed_out = (
        session.query(RuntimeJob)
        .filter(RuntimeJob.status == "acked", RuntimeJob.acked_at < cutoff)
        .all()
    )
    for job in timed_out:
        job.status = "timeout"
        job.error = job.error or "Execution exceeded runtime_job_timeout_seconds without a result."
    if timed_out:
        session.commit()


def lease_job(session: Session, agent_id: str, wait_seconds: float | None = None) -> RuntimeJob | None:
    """Long-poll: block (server-side) up to `wait_seconds` for a pending job
    targeted at this agent. Returns None if nothing arrived — the Agent is
    expected to call this again immediately, so a job is only ever delayed
    by one poll cycle, never lost."""
    settings = get_settings()
    wait_seconds = min(wait_seconds if wait_seconds is not None else settings.runtime_poll_wait_default_seconds,
                        settings.runtime_poll_wait_max_seconds)
    wait_seconds = max(wait_seconds, 0.0)

    agent = session.get(RuntimeAgent, agent_id)
    if agent is None:
        raise ValueError(f"No such runtime agent: {agent_id}")
    if agent.status == "disabled":
        raise PermissionError(f"Runtime agent is disabled: {agent_id}")
    agent.status = "online"
    agent.last_heartbeat_at = _now()
    session.commit()

    deadline = time.monotonic() + wait_seconds
    while True:
        _reclaim_expired_leases(session)
        session.expire_all()  # see jobs committed by other requests/threads
        job = (
            session.query(RuntimeJob)
            .filter(RuntimeJob.agent_id == agent_id, RuntimeJob.status == "pending")
            .order_by(RuntimeJob.created_at.asc())
            .first()
        )
        if job is not None:
            job.status = "leased"
            job.leased_at = _now()
            job.lease_expires_at = _now() + timedelta(seconds=settings.runtime_lease_ttl_seconds)
            session.commit()
            return job
        if time.monotonic() >= deadline:
            return None
        time.sleep(settings.runtime_poll_interval_seconds)


def _get_job_for_agent(session: Session, job_id: str, agent_id: str, *, allowed_statuses: set[str]) -> RuntimeJob:
    job = session.get(RuntimeJob, job_id)
    if job is None:
        raise ValueError(f"No such job: {job_id}")
    if job.agent_id != agent_id:
        raise PermissionError("Job is not leased to this agent.")
    if job.status not in allowed_statuses:
        raise ValueError(f"Job is not in an expected state for this call (current: {job.status}).")
    return job


def ack_job(session: Session, job_id: str, agent_id: str) -> RuntimeJob:
    job = _get_job_for_agent(session, job_id, agent_id, allowed_statuses={"leased"})
    job.status = "acked"
    job.acked_at = _now()
    session.commit()
    return job


def complete_job(session: Session, job_id: str, agent_id: str, result: dict) -> RuntimeJob:
    job = _get_job_for_agent(session, job_id, agent_id, allowed_statuses={"leased", "acked"})
    job.status = "completed"
    job.result_json = json.dumps(result, default=str, ensure_ascii=False)
    job.completed_at = _now()
    session.commit()
    return job


def fail_job(session: Session, job_id: str, agent_id: str, error: str) -> RuntimeJob:
    job = _get_job_for_agent(session, job_id, agent_id, allowed_statuses={"leased", "acked"})
    job.status = "failed"
    job.error = error
    job.completed_at = _now()
    session.commit()
    return job


def wait_for_result(session: Session, job_id: str, timeout_seconds: float | None = None) -> RuntimeJob:
    """Hub-side blocking wait for a dispatched job to reach a terminal
    status — the future integration point for the agentic analysis loop's
    LOCAL-permission tool dispatch (see docs/mcp/LOCAL_AGENT_DESIGN.md).
    Mirrors execute_tool()'s synchronous shape so wiring it in later does
    not change the call site's control flow. Exercised directly by tests
    and the diagnostic GET /runtime/agents/jobs/{id}/wait today."""
    settings = get_settings()
    timeout_seconds = timeout_seconds if timeout_seconds is not None else settings.runtime_job_timeout_seconds
    deadline = time.monotonic() + timeout_seconds

    while True:
        _reclaim_timed_out_jobs(session)
        session.expire_all()
        job = session.get(RuntimeJob, job_id)
        if job is None:
            raise ValueError(f"No such job: {job_id}")
        if job.status in _TERMINAL_JOB_STATUSES:
            return job
        if time.monotonic() >= deadline:
            job.status = "timeout"
            job.error = job.error or "Hub gave up waiting for the runtime agent."
            session.commit()
            return job
        time.sleep(settings.runtime_poll_interval_seconds)
