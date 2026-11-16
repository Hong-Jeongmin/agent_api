"""Package submission skeleton (docs/mcp/PACKAGE_SUBMISSION.md): manifest
checks, namespace collision, spawn+discover+schema validation, the
approve/enable/disable state machine, and the single-active-version rule —
plus that an enabled package actually becomes visible to
registry.discover_tools()/registry_snapshot(), the same functions the
agentic loop and GET /mcp/servers,/mcp/tools already use."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from backend.app.api.deps import get_db
from backend.app.core.config import get_settings
from backend.app.main import app
from backend.app.mcp import packages as package_manager
from backend.app.mcp.registry import discover_tools, registry_snapshot

GOOD_SOURCE = '''
import json
from mcp.server import MCPServer

mcp = MCPServer("Test Package", version="0.1.0")


@mcp.tool()
def ping(message: str) -> str:
    """Echo the message back in the Tool Contract shape (summary + data)."""
    return json.dumps({"summary": f"echo: {message}", "data": {"echo": message}}, ensure_ascii=False)


if __name__ == "__main__":
    mcp.run(transport="stdio")
'''

BROKEN_SOURCE = "raise RuntimeError('boom')\n"


@pytest.fixture(autouse=True)
def _isolated_packages_dir(tmp_path, monkeypatch):
    """Every submission writes real files to disk — never let that land in
    the repo's actual backend/mcp_packages/."""
    monkeypatch.setattr(get_settings(), "mcp_packages_dir", tmp_path / "mcp_packages")
    yield


def _client(session):
    app.dependency_overrides[get_db] = lambda: session
    return TestClient(app)


def _submit(client, **overrides):
    body = {
        "server_id": "qa_demo", "version": "1.0.0", "owner": "kim",
        "namespace": "qa_demo", "permission_class": "read_only",
        "description": "test package", "source_code": GOOD_SOURCE,
    }
    body.update(overrides)
    return client.post("/mcp/packages/submit", json=body)


def test_submit_valid_package_is_validated_and_discovers_its_tool(session):
    with _client(session) as client:
        resp = _submit(client)
        assert resp.status_code == 200
        pkg = resp.json()
        assert pkg["status"] == "validated"
        assert [t["name"] for t in pkg["discovered_tools"]] == ["ping"]
        assert pkg["sha256"]
    app.dependency_overrides.clear()


def test_submit_rejects_duplicate_server_id_and_version(session):
    with _client(session) as client:
        first = _submit(client)
        assert first.json()["status"] == "validated"
        second = _submit(client)
        assert second.json()["status"] == "invalid_manifest"
    app.dependency_overrides.clear()


def test_submit_rejects_disallowed_permission_class(session):
    with _client(session) as client:
        resp = _submit(client, permission_class="writes_workspace")
        assert resp.json()["status"] == "invalid_manifest"
    app.dependency_overrides.clear()


def test_submit_rejects_namespace_collision_with_static_registry(session):
    with _client(session) as client:
        resp = _submit(client, namespace="wati_demo")  # the bundled reviewed example's namespace
        assert resp.json()["status"] == "namespace_conflict"
    app.dependency_overrides.clear()


def test_submit_with_crashing_source_fails_discovery(session, monkeypatch):
    monkeypatch.setattr(get_settings(), "mcp_validation_timeout_seconds", 1.0)  # keep the crash-wait short
    with _client(session) as client:
        resp = _submit(client, source_code=BROKEN_SOURCE)
        assert resp.json()["status"] == "discovery_failed"
    app.dependency_overrides.clear()


def test_submit_runs_smoke_test_and_fails_on_mismatch(session):
    with _client(session) as client:
        resp = _submit(client, smoke={"tool": "ping", "arguments": {"message": "hi"}, "expect_contains": "nope"})
        assert resp.json()["status"] == "smoke_failed"

        ok = _submit(client, version="1.0.1",
                     smoke={"tool": "ping", "arguments": {"message": "hi"}, "expect_contains": "hi"})
        assert ok.json()["status"] == "validated"
    app.dependency_overrides.clear()


def test_approve_enable_round_trip_exposes_tool_to_discovery(session):
    with _client(session) as client:
        pkg = _submit(client).json()

        approved = client.post(f"/mcp/packages/{pkg['id']}/approve", json={"approved_by": "admin"})
        assert approved.status_code == 200
        assert approved.json()["status"] == "approved"

        enabled = client.post(f"/mcp/packages/{pkg['id']}/enable")
        assert enabled.status_code == 200
        assert enabled.json()["status"] == "enabled"

        servers = registry_snapshot()
        qa = next(s for s in servers if s["server_id"] == "qa_demo")
        assert qa["available"] is True
        assert qa["tools"][0]["name"] == "mcp_qa_demo_ping"

        tools = discover_tools()
        assert any(t.llm_name == "mcp_qa_demo_ping" for t in tools)
    app.dependency_overrides.clear()


def test_enable_requires_approved_status(session):
    with _client(session) as client:
        pkg = _submit(client).json()  # status: validated, not approved
        resp = client.post(f"/mcp/packages/{pkg['id']}/enable")
        assert resp.status_code == 409
    app.dependency_overrides.clear()


def test_enabling_new_version_demotes_the_previous_one(session):
    with _client(session) as client:
        v1 = _submit(client, version="1.0.0").json()
        client.post(f"/mcp/packages/{v1['id']}/approve", json={})
        client.post(f"/mcp/packages/{v1['id']}/enable")

        v2 = _submit(client, version="2.0.0").json()
        client.post(f"/mcp/packages/{v2['id']}/approve", json={})
        enabled_v2 = client.post(f"/mcp/packages/{v2['id']}/enable")
        assert enabled_v2.json()["status"] == "enabled"

        v1_now = client.get(f"/mcp/packages/{v1['id']}").json()
        assert v1_now["status"] == "approved"  # demoted, not disabled/rejected
    app.dependency_overrides.clear()


def test_disable_package_removes_it_from_discovery(session):
    with _client(session) as client:
        pkg = _submit(client).json()
        client.post(f"/mcp/packages/{pkg['id']}/approve", json={})
        client.post(f"/mcp/packages/{pkg['id']}/enable")
        assert any(s["server_id"] == "qa_demo" and s["available"] for s in registry_snapshot())

        disabled = client.post(f"/mcp/packages/{pkg['id']}/disable")
        assert disabled.json()["status"] == "approved"
        assert not any(s["server_id"] == "qa_demo" for s in registry_snapshot())
    app.dependency_overrides.clear()


def test_reject_package_records_reason(session):
    with _client(session) as client:
        pkg = _submit(client).json()
        resp = client.post(f"/mcp/packages/{pkg['id']}/reject", json={"reason": "duplicates an existing tool"})
        assert resp.status_code == 200
        assert resp.json()["status"] == "rejected"
        assert resp.json()["reject_reason"] == "duplicates an existing tool"
    app.dependency_overrides.clear()


def test_unknown_package_is_404(session):
    with _client(session) as client:
        assert client.get("/mcp/packages/does-not-exist").status_code == 404
        assert client.post("/mcp/packages/does-not-exist/approve", json={}).status_code == 404
    app.dependency_overrides.clear()


def test_revalidate_detects_file_edited_on_disk(session):
    with _client(session) as client:
        pkg = _submit(client).json()
    app.dependency_overrides.clear()

    row = package_manager.get_package(session, pkg["id"])
    from pathlib import Path
    Path(row.storage_dir, row.entrypoint_rel_path).write_text(GOOD_SOURCE + "\n# tampered\n", encoding="utf-8")

    revalidated = package_manager.revalidate_package(session, pkg["id"])
    assert revalidated.status == "hash_mismatch"
