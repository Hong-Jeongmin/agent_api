"""The same checks the Hub runs on submission (backend/app/mcp/packages.py,
steps 4–6b: spawn → tools/list → input-schema contract → smoke call → output
contract), with the same log-line format, so a kit that passes here passes
there. The spawn code mirrors backend/app/mcp/stdio.py's _list_at/_call_at —
duplicated (not imported) because a kit cannot import the Hub."""

from __future__ import annotations

import asyncio
import json
import os
import sys
from pathlib import Path
from typing import Any

from mcp import Client, StdioServerParameters

from . import contract, mock_hub

KIT_ROOT = Path(__file__).resolve().parent.parent
SERVER = KIT_ROOT / "server.py"
MANIFEST = KIT_ROOT / "manifest.json"
TIMEOUT_SECONDS = 30.0
_INHERITED_ENV_KEYS = ("PATH", "HOME", "SYSTEMROOT", "TEMP", "TMP", "LANG", "LC_ALL")


def load_manifest() -> dict[str, Any]:
    return json.loads(MANIFEST.read_text(encoding="utf-8"))


def _params(hub_url: str) -> StdioServerParameters:
    env = {k: os.environ[k] for k in _INHERITED_ENV_KEYS if k in os.environ}
    env["WATI_HUB_URL"] = hub_url
    return StdioServerParameters(command=sys.executable, args=[str(SERVER)], cwd=str(KIT_ROOT), env=env)


async def _list(hub_url: str) -> list[Any]:
    async with Client(_params(hub_url), read_timeout_seconds=TIMEOUT_SECONDS) as client:
        return (await asyncio.wait_for(client.list_tools(), timeout=TIMEOUT_SECONDS)).tools


async def _call(hub_url: str, name: str, arguments: dict[str, Any]) -> Any:
    async with Client(_params(hub_url), read_timeout_seconds=TIMEOUT_SECONDS) as client:
        return await asyncio.wait_for(client.call_tool(name, arguments), timeout=TIMEOUT_SECONDS)


def list_tools(hub_url: str) -> list[Any]:
    return asyncio.run(_list(hub_url))


def call_tool(hub_url: str, name: str, arguments: dict[str, Any]) -> Any:
    return asyncio.run(_call(hub_url, name, arguments))


def result_text(result: Any) -> str:
    content = getattr(result, "content", []) or []
    return "\n".join(getattr(c, "text", "") for c in content if getattr(c, "type", "") == "text")


def is_error(result: Any) -> bool:
    return bool(getattr(result, "is_error", getattr(result, "isError", False)))


example_args = contract.example_arguments  # same defaults the Hub form pre-fills


def run(hub_url: str | None = None) -> tuple[bool, list[str]]:
    """Returns (passed, log_lines). Starts a mock Hub on fixtures/ unless a
    real one is given."""
    log: list[str] = []
    server = None
    if not hub_url:
        server, hub_url = mock_hub.start()
        log.append(f"data: mock hub {hub_url} serving fixtures/")
    else:
        log.append(f"data: hub {hub_url}")

    def failed(status: str, message: str) -> tuple[bool, list[str]]:
        log.append(f"FAILED ({status}): {message}")
        return False, log

    try:
        if not SERVER.is_file():
            return failed("discovery_failed", "server.py not found")
        manifest = load_manifest()
        try:
            tools = list_tools(hub_url)
        except Exception as exc:  # noqa: BLE001 - reported as the Hub would
            return failed("discovery_failed", f"{type(exc).__name__}: {exc}")
        if not tools:
            return failed("discovery_failed", "package exposes no tools")
        log.append(f"discovery: {len(tools)} tool(s) — " + ", ".join(t.name for t in tools))

        discovered = [{"name": t.name, "input_schema": t.input_schema} for t in tools]
        violations = contract.check_schema_contract(discovered)
        if violations:
            return failed("contract_violation", "; ".join(violations))
        log.append("contract(schema): ok")

        declared = {t["name"] for t in manifest.get("tools", []) if isinstance(t, dict)}
        undeclared = [t.name for t in tools if t.name not in declared]
        if declared and undeclared:
            log.append(f"warning: manifest.tools에 없는 tool: {', '.join(undeclared)} (리뷰 화면에 선언으로 안 보임)")

        smoke = manifest.get("smoke") or {}
        tool_name = smoke.get("tool") or tools[0].name
        schema = next((t.input_schema for t in tools if t.name == tool_name), None)
        if schema is None:
            return failed("smoke_failed", f"smoke tool '{tool_name}' is not exposed by server.py")
        arguments = smoke.get("arguments") or example_args(schema)
        try:
            result = call_tool(hub_url, tool_name, arguments)
        except Exception as exc:  # noqa: BLE001
            return failed("smoke_failed", f"{type(exc).__name__}: {exc}")
        text = result_text(result)
        if is_error(result):
            return failed("smoke_failed", f"{tool_name} returned isError: {text[:600]}")
        expect = smoke.get("expect_contains")
        if expect and expect not in text:
            return failed("smoke_failed", f"result did not contain {expect!r}")
        log.append(f"smoke: ok ({tool_name} {json.dumps(arguments, ensure_ascii=False)})")

        violations = contract.check_output_contract(text)
        if violations:
            return failed("contract_violation", "; ".join(f"output: {v}" for v in violations))
        log.append("contract(output): ok")
        log.append("result: validated (locally) — `python -m wati_kit submit --hub URL` to register")
        return True, log
    finally:
        if server is not None:
            server.shutdown()
