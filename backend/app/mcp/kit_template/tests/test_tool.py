"""Tests for this kit's tools — `python -m wati_kit test`.

The contract test below is fixed: every tool server.py exposes is called once
(with manifest.json's smoke arguments, or the contract's example values) and
must satisfy the Tool Contract. Add your domain assertions where marked —
e.g. that an edge-ring tool really reports a higher edge fail rate than center
on the ABC123 fixture, whose defects are concentrated at the edge."""

from __future__ import annotations

import json

import pytest

from wati_kit import contract, mock_hub, validate


@pytest.fixture(scope="session")
def hub():
    server, url = mock_hub.start()
    yield url
    server.shutdown()


@pytest.fixture(scope="session")
def tools(hub):
    return {t.name: t for t in validate.list_tools(hub)}


def _arguments(name: str, tool, manifest: dict) -> dict:
    smoke = manifest.get("smoke") or {}
    if smoke.get("tool") == name and smoke.get("arguments"):
        return smoke["arguments"]
    return validate.example_args(tool.input_schema)


def test_every_tool_follows_the_contract(hub, tools):
    assert tools, "server.py exposes no tools"
    manifest = validate.load_manifest()
    discovered = [{"name": t.name, "input_schema": t.input_schema} for t in tools.values()]
    assert contract.check_schema_contract(discovered) == []

    for name, tool in tools.items():
        result = validate.call_tool(hub, name, _arguments(name, tool, manifest))
        text = validate.result_text(result)
        assert not validate.is_error(result), text
        assert contract.check_output_contract(text) == [], text
        payload = json.loads(text)
        assert payload["summary"].strip()
        # TODO: 도메인 assert — 예)
        # if name == "edge_ring_ratio":
        #     assert payload["data"]["edge_fail_pct"] > payload["data"]["center_fail_pct"]
