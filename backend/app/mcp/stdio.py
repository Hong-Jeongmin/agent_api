from __future__ import annotations

import asyncio
import hashlib
import os
import sys
from pathlib import Path
from typing import Any

from mcp import Client, StdioServerParameters

from backend.app.core.config import get_settings
from backend.app.mcp.registry import MCPServerSpec


REPO_ROOT = Path(__file__).resolve().parents[3]
CALL_TIMEOUT_SECONDS = 8.0
_ENTRYPOINTS = {
    "wati_demo": REPO_ROOT / "EXAMPLE_MCP_SERVER" / "server.py",
}
# Only these parent-process variables reach a spawned server (minimal env —
# MCP_ARCHITECTURE.md security section); nothing a developer or the model
# controls is forwarded.
_INHERITED_ENV_KEYS = ("PATH", "HOME", "SYSTEMROOT", "TEMP", "TMP", "LANG", "LC_ALL")


def _spawn_env() -> dict[str, str]:
    """WATI_HUB_URL is how a Tool-Contract package finds the Hub's read-only
    /data API (docs/mcp/TOOL_CONTRACT.md) — set by the Hub, never by the package."""
    env = {k: os.environ[k] for k in _INHERITED_ENV_KEYS if k in os.environ}
    env["WATI_HUB_URL"] = get_settings().hub_public_url
    return env


def _resolve_package_entrypoint(pkg_ref: str) -> Path:
    """`pkg_ref` is `pkg:<McpPackage.id>` (see registry.load_enabled_packages
    — docs/mcp/PACKAGE_SUBMISSION.md). Re-verifies the stored SHA-256 against
    the file on disk right before every spawn, independently of whatever was
    checked at validation/approval time — defends against the file changing
    after approval (MCP_ARCHITECTURE.md: "pinned by immutable version and
    SHA-256")."""
    from backend.app.core.db import McpPackage, get_session

    pkg_id = pkg_ref.removeprefix("pkg:")
    session = get_session()
    try:
        pkg = session.get(McpPackage, pkg_id)
        if pkg is None or pkg.status != "enabled":
            raise PermissionError(f"Package is not enabled: {pkg_ref}")
        script = Path(pkg.storage_dir) / pkg.entrypoint_rel_path
        if not script.is_file():
            raise PermissionError(f"Package entrypoint missing on disk: {pkg_ref}")
        digest = hashlib.sha256(script.read_bytes()).hexdigest()
        if digest != pkg.sha256:
            raise PermissionError(f"Package hash mismatch on disk, refusing to run: {pkg_ref}")
        return script
    finally:
        session.close()


def _server_parameters(spec: MCPServerSpec) -> StdioServerParameters:
    if not spec.runnable:
        raise PermissionError(f"MCP server is not approved or enabled: {spec.server_id}")
    if spec.entrypoint_key.startswith("pkg:"):
        script = _resolve_package_entrypoint(spec.entrypoint_key)
        cwd = script.parent  # package-specific working directory (MCP_ARCHITECTURE.md security section)
    else:
        script = _ENTRYPOINTS.get(spec.entrypoint_key)
        cwd = REPO_ROOT
    if script is None or not script.is_file():
        raise PermissionError(f"MCP server is not approved or has no trusted entrypoint: {spec.server_id}")
    return StdioServerParameters(
        command=sys.executable,
        args=[str(script)],
        cwd=str(cwd),
        env=_spawn_env(),
    )


async def _list(spec: MCPServerSpec) -> list[Any]:
    async with Client(_server_parameters(spec), read_timeout_seconds=CALL_TIMEOUT_SECONDS) as client:
        result = await asyncio.wait_for(client.list_tools(), timeout=CALL_TIMEOUT_SECONDS)
        return result.tools


async def _call(spec: MCPServerSpec, name: str, arguments: dict[str, Any]) -> Any:
    async with Client(_server_parameters(spec), read_timeout_seconds=CALL_TIMEOUT_SECONDS) as client:
        return await asyncio.wait_for(client.call_tool(name, arguments), timeout=CALL_TIMEOUT_SECONDS)


def list_server_tools(spec: MCPServerSpec) -> list[Any]:
    return asyncio.run(_list(spec))


def call_server_tool(spec: MCPServerSpec, name: str, arguments: dict[str, Any]) -> Any:
    return asyncio.run(_call(spec, name, arguments))


# --- path-based primitives for validating a not-yet-approved submission -----
# Used only by backend/app/mcp/packages.py while validating/revalidating a
# submission. These never consult approval/enabled state — they exist so the
# Hub can spawn and probe a freshly submitted script before it has (or ever
# gets) a registry entry at all.


async def _list_at(script: Path, cwd: Path, timeout: float) -> list[Any]:
    params = StdioServerParameters(command=sys.executable, args=[str(script)], cwd=str(cwd), env=_spawn_env())
    async with Client(params, read_timeout_seconds=timeout) as client:
        result = await asyncio.wait_for(client.list_tools(), timeout=timeout)
        return result.tools


async def _call_at(script: Path, cwd: Path, name: str, arguments: dict[str, Any], timeout: float) -> Any:
    params = StdioServerParameters(command=sys.executable, args=[str(script)], cwd=str(cwd), env=_spawn_env())
    async with Client(params, read_timeout_seconds=timeout) as client:
        return await asyncio.wait_for(client.call_tool(name, arguments), timeout=timeout)


def list_tools_at_path(script: Path, cwd: Path, timeout: float = CALL_TIMEOUT_SECONDS) -> list[Any]:
    return asyncio.run(_list_at(script, cwd, timeout))


def call_tool_at_path(script: Path, cwd: Path, name: str, arguments: dict[str, Any],
                       timeout: float = CALL_TIMEOUT_SECONDS) -> Any:
    return asyncio.run(_call_at(script, cwd, name, arguments, timeout))
