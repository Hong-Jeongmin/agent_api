"""WATI Tool Contract (docs/mcp/TOOL_CONTRACT.md): the scaffold the form
generates really runs as an MCP server and satisfies the contract checks the
validation pipeline applies, and each check rejects what it is meant to.

The scaffold's wati_die/... helpers call the Hub's /data API over HTTP; there
is no live server under TestClient, so the end-to-end case uses a tool whose
body does not touch data (the contract is about shape, not about data)."""

from __future__ import annotations

import json

import pytest
from fastapi.testclient import TestClient

from backend.app.api.deps import get_db
from backend.app.core.config import get_settings
from backend.app.main import app
from backend.app.mcp import stdio
from backend.app.mcp.contract import (
    STANDARD_PARAMS,
    check_output_contract,
    check_schema_contract,
    contract_descriptor,
    render_scaffold,
)


@pytest.fixture(autouse=True)
def _isolated_packages_dir(tmp_path, monkeypatch):
    monkeypatch.setattr(get_settings(), "mcp_packages_dir", tmp_path / "mcp_packages")
    yield


def test_descriptor_exposes_vocabulary_the_form_needs():
    d = contract_descriptor()
    assert {p["name"] for p in d["params"]} >= {"lot_id", "wafer_id", "test_name", "bin_no", "chip_id"}
    assert "VTH_P1" in d["test_items"] and any(b["bin_no"] == 7 for b in d["bins"])
    assert d["output"]["required"] == ["summary", "data"]
    assert {c["key"] for c in d["categories"]} >= {"yield", "spatial", "equipment"}


def test_scaffold_compiles_and_uses_standard_param_types():
    src = render_scaffold(
        server_id="edge_ring", version="1.0.0", description="edge ring", domain_category="spatial",
        tools=[{"name": "edge_ring_ratio", "description": "edge ring 불량률",
                "params": [{"name": "lot_id"}, {"name": "wafer_id", "required": False},
                           {"name": "bin_no", "type": "string"}]}],  # standard name wins over a wrong declared type
    )
    compile(src, "server.py", "exec")
    assert "def edge_ring_ratio(lot_id: str, bin_no: int, wafer_id: str | None = None) -> str:" in src
    assert "def wati_die(" in src and "def wati_result(" in src
    assert 'WATI_HUB_URL = os.environ.get("WATI_HUB_URL"' in src


def test_scaffold_rejects_bad_declarations():
    with pytest.raises(ValueError):
        render_scaffold(server_id="x", version="1", description="", domain_category="spatial", tools=[])
    with pytest.raises(ValueError):
        render_scaffold(server_id="x", version="1", description="", domain_category="nope",
                        tools=[{"name": "t", "params": []}])
    with pytest.raises(ValueError):
        render_scaffold(server_id="x", version="1", description="", domain_category="",
                        tools=[{"name": "t", "params": [{"name": "df", "type": "object"}]}])


def test_scaffolded_server_runs_and_its_output_passes_the_contract(tmp_path):
    src = render_scaffold(
        server_id="qa_pure", version="1.0.0", description="", domain_category="yield",
        tools=[{"name": "delta", "description": "수율 차이", "params": [{"name": "actual", "type": "number"},
                                                                       {"name": "target", "type": "number"}]}],
    )
    # fill the TODO body the way a developer would — no data helper calls
    src = src.replace(
        '    # TODO: 계산\n    data = {}\n    return wati_result(summary="TODO: 한국어 1~2문장", data=data)',
        '    data = {"delta": actual - target}\n    return wati_result(summary=f"목표 대비 {actual - target:+.1f}p", data=data)',
    )
    script = tmp_path / "server.py"
    script.write_text(src, encoding="utf-8")

    tools = stdio.list_tools_at_path(script, tmp_path, timeout=8.0)
    assert [t.name for t in tools] == ["delta"]
    discovered = [{"name": t.name, "input_schema": t.input_schema} for t in tools]
    assert check_schema_contract(discovered) == []

    result = stdio.call_tool_at_path(script, tmp_path, "delta", {"actual": 94.0, "target": 95.0}, timeout=8.0)
    text = result.content[0].text
    assert check_output_contract(text) == []
    assert json.loads(text)["data"]["delta"] == -1.0


def test_schema_contract_rejects_wrong_standard_type_and_non_scalar_params():
    violations = check_schema_contract([{"name": "t", "input_schema": {"properties": {
        "lot_id": {"type": "integer"},
        "die_df": {"type": "object"},
        "wafer_id": {"anyOf": [{"type": "string"}, {"type": "null"}]},  # Optional[str] is fine
        "ratio": {"type": "number"},
    }}}])
    assert len(violations) == 2
    assert any("lot_id" in v for v in violations) and any("die_df" in v for v in violations)


def test_output_contract_requires_summary_and_data_and_caps_table():
    assert check_output_contract("not json")
    assert check_output_contract(json.dumps({"echo": 1}))
    assert check_output_contract(json.dumps({"summary": "", "data": {}}))
    assert check_output_contract(json.dumps({"summary": "ok", "data": {}, "table": [{}] * 6}))
    assert check_output_contract(json.dumps({"summary": "ok", "data": {}, "confidence": "sure"}))
    assert check_output_contract(json.dumps({"summary": "ok", "data": {"a": 1}, "table": [{"a": 1}]})) == []


def test_submission_without_contract_output_is_contract_violation(session):
    bad = '''
import json
from mcp.server import MCPServer
mcp = MCPServer("bad", version="0.1.0")

@mcp.tool()
def leak(lot_id: str) -> str:
    """returns the wrong shape"""
    return json.dumps({"echo": lot_id})

if __name__ == "__main__":
    mcp.run(transport="stdio")
'''
    app.dependency_overrides[get_db] = lambda: session
    try:
        with TestClient(app) as client:
            resp = client.post("/mcp/packages/submit", json={
                "server_id": "qa_bad", "version": "1.0.0", "source_code": bad, "domain_category": "yield",
                "smoke": {"tool": "leak", "arguments": {"lot_id": "ABC123"}},
            })
            body = resp.json()
            assert body["status"] == "contract_violation"
            assert "summary" in body["validation_log"]

            # the scaffold endpoint is reachable and returns compilable code
            scaffold = client.post("/mcp/packages/scaffold", json={
                "server_id": "qa_ok", "domain_category": "spatial",
                "tools": [{"name": "t", "params": [{"name": "lot_id"}]}],
            })
            assert scaffold.status_code == 200
            compile(scaffold.json()["source_code"], "server.py", "exec")
            assert client.get("/mcp/packages/contract").json()["version"] == "v1"
    finally:
        app.dependency_overrides.clear()


def test_standard_param_types_are_scalar():
    assert all(meta["type"] in ("string", "integer", "number", "boolean") for meta in STANDARD_PARAMS.values())
