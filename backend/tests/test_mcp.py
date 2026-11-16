from dataclasses import replace

import pytest
from fastapi.testclient import TestClient

from backend.app.api.deps import get_db
from backend.app.main import app

from backend.app.mcp.registry import MCPTool, discover_tools, load_servers
from backend.app.mcp.stdio import _server_parameters, call_server_tool


def test_stdio_discovery_and_call_use_official_sdk():
    tool = next(t for t in discover_tools() if t.llm_name == "mcp_wati_demo_calculate_yield_delta")
    assert tool.input_schema["type"] == "object"
    assert set(tool.input_schema["required"]) == {"actual_yield_pct", "target_yield_pct"}

    result = call_server_tool(
        tool.server,
        tool.tool_name,
        {"actual_yield_pct": 94.0, "target_yield_pct": 95.0},
    )
    assert result.is_error is False
    assert '"status": "below_target"' in result.content[0].text

    invalid = call_server_tool(
        tool.server,
        tool.tool_name,
        {"actual_yield_pct": 101.0, "target_yield_pct": 95.0},
    )
    assert invalid.is_error is True


def test_disabled_server_cannot_be_started():
    server = replace(load_servers()[0], enabled=False)
    with pytest.raises(PermissionError):
        _server_parameters(server)


def test_revalidation_failure_returns_tool_error(monkeypatch, session, thread):
    from backend.app.orchestrator import agentic_analysis

    server = load_servers()[0]
    tool = MCPTool(server, "example", "mcp_wati_demo_example", "example tool", {"type": "object"})

    def fail_revalidation(_):
        raise TimeoutError

    monkeypatch.setattr(agentic_analysis, "find_tool", fail_revalidation)
    output, is_error = agentic_analysis._mcp_tool_result(
        tool,
        {},
        session=session,
        thread_id=thread.id,
        turn_id="mcp-test",
        step_index=1,
    )
    assert is_error is True
    assert '"error": "TimeoutError"' in output


def test_registry_api_lists_discovered_approved_tools(session):
    app.dependency_overrides[get_db] = lambda: session
    try:
        with TestClient(app) as client:
            servers = client.get("/mcp/servers")
            assert servers.status_code == 200
            assert servers.json()[0]["available"] is True
            tools = client.get("/mcp/tools")
            assert tools.status_code == 200
            assert "mcp_wati_demo_calculate_yield_delta" in {tool["name"] for tool in tools.json()}
    finally:
        app.dependency_overrides.clear()
