from __future__ import annotations

import json
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any


REGISTRY_PATH = Path(__file__).with_name("registry.json")
_SAFE_ID = re.compile(r"^[a-z][a-z0-9_]{0,31}$")
_MAX_SCHEMA_BYTES = 32_000
_MAX_DESCRIPTION_CHARS = 1_000


@dataclass(frozen=True)
class MCPServerSpec:
    server_id: str
    version: str
    execution_target: str
    transport: str
    namespace: str
    approval_status: str
    enabled: bool
    entrypoint_key: str

    @property
    def runnable(self) -> bool:
        return self.approval_status == "approved" and self.enabled


@dataclass(frozen=True)
class MCPTool:
    server: MCPServerSpec
    tool_name: str
    llm_name: str
    description: str
    input_schema: dict[str, Any]

    def as_anthropic_tool(self) -> dict[str, Any]:
        return {
            "name": self.llm_name,
            "description": self.description,
            "input_schema": self.input_schema,
        }


def load_servers(path: Path = REGISTRY_PATH) -> list[MCPServerSpec]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict) or not isinstance(payload.get("servers"), list):
        raise ValueError("MCP registry must contain a 'servers' array")
    servers: list[MCPServerSpec] = []
    seen: set[str] = set()
    for raw in payload["servers"]:
        if not isinstance(raw, dict):
            raise ValueError("MCP registry entries must be objects")
        spec = MCPServerSpec(**raw)
        if not _SAFE_ID.fullmatch(spec.server_id) or not _SAFE_ID.fullmatch(spec.namespace):
            raise ValueError(f"Invalid MCP server id or namespace: {spec.server_id!r}")
        if spec.server_id in seen:
            raise ValueError(f"Duplicate MCP server id: {spec.server_id}")
        if spec.execution_target != "local" or spec.transport != "stdio":
            raise ValueError(f"Unsupported MVP target/transport for {spec.server_id}")
        seen.add(spec.server_id)
        servers.append(spec)
    return servers


def load_enabled_packages() -> list[MCPServerSpec]:
    """Enabled, hash-pinned developer-submitted packages
    (docs/mcp/PACKAGE_SUBMISSION.md), alongside the static reviewed
    `registry.json` servers from load_servers(). Opens its own short-lived
    session since this runs from module-level discovery code with no
    request context — see api/deps.py's get_db for the request-scoped
    equivalent used elsewhere."""
    from backend.app.core.db import McpPackage, get_session

    session = get_session()
    try:
        pkgs = session.query(McpPackage).filter(McpPackage.status == "enabled").all()
        return [
            MCPServerSpec(
                server_id=p.server_id, version=p.version, execution_target="local", transport="stdio",
                namespace=p.namespace, approval_status="approved", enabled=True, entrypoint_key=f"pkg:{p.id}",
            )
            for p in pkgs
        ]
    finally:
        session.close()


def _all_servers() -> list[MCPServerSpec]:
    """Static reviewed servers + enabled submitted packages, as one list —
    the single source discover_tools()/registry_snapshot() iterate. Packages
    are additive: with none enabled this is identical to load_servers()."""
    return [*load_servers(), *load_enabled_packages()]


def namespaced_tool_name(server: MCPServerSpec, tool_name: str) -> str:
    normalized = re.sub(r"[^a-zA-Z0-9_]", "_", tool_name)
    result = f"mcp_{server.namespace}_{normalized}"
    if len(result) > 64:
        raise ValueError(f"Namespaced MCP tool name exceeds 64 characters: {result}")
    return result


def to_mcp_tool(server: MCPServerSpec, tool: Any) -> MCPTool:
    name = getattr(tool, "name", "")
    schema = getattr(tool, "input_schema", None)
    description = getattr(tool, "description", None) or "MCP tool"
    if not isinstance(name, str) or not name or len(name) > 128:
        raise ValueError("MCP tool name is invalid")
    if not isinstance(schema, dict) or schema.get("type") != "object":
        raise ValueError(f"MCP tool {name} must declare an object inputSchema")
    if len(json.dumps(schema, ensure_ascii=False).encode("utf-8")) > _MAX_SCHEMA_BYTES:
        raise ValueError(f"MCP tool {name} inputSchema exceeds the MVP size limit")
    return MCPTool(
        server=server,
        tool_name=name,
        llm_name=namespaced_tool_name(server, name),
        description=description[:_MAX_DESCRIPTION_CHARS],
        input_schema=schema,
    )


def discover_tools() -> list[MCPTool]:
    from backend.app.mcp.stdio import list_server_tools

    found: list[MCPTool] = []
    seen: set[str] = set()
    for server in _all_servers():
        if not server.runnable:
            continue
        for raw_tool in list_server_tools(server):
            tool = to_mcp_tool(server, raw_tool)
            if tool.llm_name in seen:
                raise ValueError(f"Namespaced MCP tool collision: {tool.llm_name}")
            seen.add(tool.llm_name)
            found.append(tool)
    return found


def find_tool(llm_name: str, tools: list[MCPTool] | None = None) -> MCPTool | None:
    return next((tool for tool in (tools if tools is not None else discover_tools()) if tool.llm_name == llm_name), None)


def registry_snapshot() -> list[dict[str, Any]]:
    from backend.app.mcp.stdio import list_server_tools

    result = []
    for server in _all_servers():
        entry: dict[str, Any] = {
            "server_id": server.server_id,
            "version": server.version,
            "execution_target": server.execution_target,
            "transport": server.transport,
            "namespace": server.namespace,
            "approval_status": server.approval_status,
            "enabled": server.enabled,
            "tools": [],
            "available": False,
        }
        if server.runnable:
            try:
                entry["tools"] = [to_mcp_tool(server, t).as_anthropic_tool() for t in list_server_tools(server)]
                entry["available"] = True
            except Exception as exc:  # status endpoint reports availability without exposing child output
                entry["error"] = type(exc).__name__
        result.append(entry)
    return result
