"""Runtime Agent enrollment + job-lease channel skeleton
(docs/mcp/LOCAL_AGENT_DESIGN.md). Mixes direct manager calls (for lease/
timeout internals that need to manipulate time boundaries precisely) with
calls through the HTTP API (for the public contract), matching this
repository's existing test_mcp.py style."""

from __future__ import annotations

from datetime import timedelta

from fastapi.testclient import TestClient

from backend.app.api.deps import get_db
from backend.app.core.db import RuntimeJob
from backend.app.main import app
from backend.app.runtime_agents import manager as runtime_agent_manager


def _client(session):
    app.dependency_overrides[get_db] = lambda: session
    return TestClient(app)


def test_enroll_and_heartbeat_via_api(session):
    with _client(session) as client:
        enrolled = client.post("/runtime/agents/enroll", json={"owner": "kim", "hostname": "WS-01"})
        assert enrolled.status_code == 200
        agent = enrolled.json()
        assert agent["status"] == "enrolled"
        assert agent["owner"] == "kim"

        beat = client.post(f"/runtime/agents/{agent['id']}/heartbeat")
        assert beat.status_code == 200
        assert beat.json()["status"] == "online"

        listed = client.get("/runtime/agents")
        assert listed.status_code == 200
        assert any(a["id"] == agent["id"] for a in listed.json())
    app.dependency_overrides.clear()


def test_heartbeat_unknown_agent_is_404(session):
    with _client(session) as client:
        resp = client.post("/runtime/agents/does-not-exist/heartbeat")
        assert resp.status_code == 404
    app.dependency_overrides.clear()


def test_job_lease_ack_complete_round_trip_via_api(session):
    with _client(session) as client:
        agent = client.post("/runtime/agents/enroll", json={"owner": "kim", "hostname": "WS-01"}).json()

        created = client.post("/runtime/agents/jobs", json={
            "agent_id": agent["id"], "server_id": "wati_demo", "tool_name": "calculate_yield_delta",
            "arguments": {"actual_yield_pct": 94.0, "target_yield_pct": 95.0},
        })
        assert created.status_code == 200
        job = created.json()
        assert job["status"] == "pending"

        leased = client.get("/runtime/agents/jobs/lease", params={"agent_id": agent["id"], "wait_seconds": 1})
        assert leased.status_code == 200
        leased_job = leased.json()
        assert leased_job["id"] == job["id"]
        assert leased_job["status"] == "leased"

        acked = client.post(f"/runtime/agents/jobs/{job['id']}/ack", json={"agent_id": agent["id"]})
        assert acked.status_code == 200
        assert acked.json()["status"] == "acked"

        completed = client.post(f"/runtime/agents/jobs/{job['id']}/complete", json={
            "agent_id": agent["id"], "result": {"delta_percentage_points": -1.0},
        })
        assert completed.status_code == 200
        assert completed.json()["status"] == "completed"
        assert completed.json()["result"] == {"delta_percentage_points": -1.0}

        fetched = client.get(f"/runtime/agents/jobs/{job['id']}")
        assert fetched.json()["status"] == "completed"
    app.dependency_overrides.clear()


def test_lease_returns_null_when_no_job_pending(session):
    with _client(session) as client:
        agent = client.post("/runtime/agents/enroll", json={"owner": "kim", "hostname": "WS-01"}).json()
        resp = client.get("/runtime/agents/jobs/lease", params={"agent_id": agent["id"], "wait_seconds": 0.3})
        assert resp.status_code == 200
        assert resp.json() is None
    app.dependency_overrides.clear()


def test_lease_unknown_agent_is_404(session):
    with _client(session) as client:
        resp = client.get("/runtime/agents/jobs/lease", params={"agent_id": "nope", "wait_seconds": 0.2})
        assert resp.status_code == 404
    app.dependency_overrides.clear()


def test_disabled_agent_cannot_lease(session):
    with _client(session) as client:
        agent = client.post("/runtime/agents/enroll", json={"owner": "kim", "hostname": "WS-01"}).json()
        disabled = client.post(f"/runtime/agents/{agent['id']}/disable")
        assert disabled.status_code == 200
        assert disabled.json()["status"] == "disabled"

        resp = client.get("/runtime/agents/jobs/lease", params={"agent_id": agent["id"], "wait_seconds": 0.2})
        assert resp.status_code == 403
    app.dependency_overrides.clear()


def test_complete_job_rejects_wrong_agent(session):
    with _client(session) as client:
        agent_a = client.post("/runtime/agents/enroll", json={"owner": "kim", "hostname": "WS-01"}).json()
        agent_b = client.post("/runtime/agents/enroll", json={"owner": "lee", "hostname": "WS-02"}).json()

        job = client.post("/runtime/agents/jobs", json={
            "agent_id": agent_a["id"], "tool_name": "calculate_yield_delta", "arguments": {},
        }).json()
        client.get("/runtime/agents/jobs/lease", params={"agent_id": agent_a["id"], "wait_seconds": 1})

        resp = client.post(f"/runtime/agents/jobs/{job['id']}/complete", json={
            "agent_id": agent_b["id"], "result": {},
        })
        assert resp.status_code == 403
    app.dependency_overrides.clear()


def test_wait_for_result_times_out_when_job_never_completes(session, thread):
    agent = runtime_agent_manager.enroll(session, owner="kim", hostname="WS-01")
    job = runtime_agent_manager.create_job(
        session, agent_id=agent.id, server_id="wati_demo", tool_name="calculate_yield_delta", arguments={},
    )
    result = runtime_agent_manager.wait_for_result(session, job.id, timeout_seconds=0.3)
    assert result.status == "timeout"
    assert result.error  # some explanation was recorded, exact wording not asserted


def test_expired_lease_is_reclaimed_to_pending(session):
    """A job the agent leased but never ack'd must come back to `pending`
    once its lease expires, so a reconnect can pick it up again — the
    message-queue visibility-timeout pattern this channel relies on."""
    agent = runtime_agent_manager.enroll(session, owner="kim", hostname="WS-01")
    job = runtime_agent_manager.create_job(
        session, agent_id=agent.id, server_id="wati_demo", tool_name="calculate_yield_delta", arguments={},
    )
    leased = runtime_agent_manager.lease_job(session, agent.id, wait_seconds=0)
    assert leased is not None and leased.id == job.id

    # simulate the lease having expired in the past
    row = session.get(RuntimeJob, job.id)
    row.lease_expires_at = row.leased_at - timedelta(seconds=1)
    session.commit()

    re_leased = runtime_agent_manager.lease_job(session, agent.id, wait_seconds=0)
    assert re_leased is not None and re_leased.id == job.id
    assert re_leased.status == "leased"


def test_acked_job_without_result_times_out_on_next_wait_check(session):
    agent = runtime_agent_manager.enroll(session, owner="kim", hostname="WS-01")
    job = runtime_agent_manager.create_job(
        session, agent_id=agent.id, server_id="wati_demo", tool_name="calculate_yield_delta", arguments={},
    )
    runtime_agent_manager.lease_job(session, agent.id, wait_seconds=0)
    runtime_agent_manager.ack_job(session, job.id, agent.id)

    row = session.get(RuntimeJob, job.id)
    row.acked_at = row.acked_at - timedelta(seconds=10_000)  # force past any job timeout
    session.commit()

    runtime_agent_manager._reclaim_timed_out_jobs(session)
    assert session.get(RuntimeJob, job.id).status == "timeout"
