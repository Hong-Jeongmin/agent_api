"""Versioned MCP package submission (docs/mcp/PACKAGE_SUBMISSION.md) — a
developer-facing counterpart to the reviewed static entry in
backend/app/mcp/registry.json. A developer submits one Python stdio-server
file + a small manifest; this module validates it synchronously (manifest
fields, namespace collision, spawn + tools/list + schema check, optional
smoke test) and records every step so an admin can read *why* a package is
or isn't ready to approve without re-running anything themselves.

State machine (see McpPackage's docstring in core/db.py for the full
picture): submit_package() always returns a row — a validation failure is a
status, not an exception, so the developer gets the same object back whether
validation passed or failed and can read `validation_log` either way.

Only approve_package/enable_package move a package towards being discovered
by the agentic loop (backend/app/mcp/registry.py's load_enabled_packages());
submission and validation alone never make a package runnable."""

from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path

from sqlalchemy.orm import Session

from backend.app.core.config import get_settings
from backend.app.core.db import McpPackage
from backend.app.mcp import stdio
from backend.app.mcp.contract import check_output_contract, check_schema_contract
from backend.app.mcp.registry import _MAX_DESCRIPTION_CHARS, _SAFE_ID, MCPServerSpec, load_servers, to_mcp_tool

# Sensitive writes/deletes/external transmission need HITL wiring this
# submission path does not have yet (see MCP_ARCHITECTURE.md's security
# section) — only read-only packages may be submitted until that exists.
ALLOWED_PERMISSION_CLASSES = {"read_only"}


def _now() -> datetime:
    return datetime.now(timezone.utc)


class PackageNotFoundError(ValueError):
    pass


class PackageStateError(ValueError):
    """A state-transition call (approve/enable/...) was made from a status
    that does not allow it."""


class PackageValidationError(ValueError):
    """Raised internally during submit/revalidate; always caught by the
    caller in this module and turned into a package status — never escapes
    to API routes."""

    def __init__(self, status: str, message: str):
        super().__init__(message)
        self.status = status


# --- validation steps ---------------------------------------------------


def _check_manifest(session: Session, *, server_id: str, version: str, namespace: str,
                     permission_class: str, description: str, source_code: str) -> None:
    if not _SAFE_ID.fullmatch(server_id):
        raise PackageValidationError("invalid_manifest", f"server_id must match {_SAFE_ID.pattern}")
    if not _SAFE_ID.fullmatch(namespace):
        raise PackageValidationError("invalid_manifest", f"namespace must match {_SAFE_ID.pattern}")
    if not version or len(version) > 32:
        raise PackageValidationError("invalid_manifest", "version must be a non-empty string up to 32 chars")
    if permission_class not in ALLOWED_PERMISSION_CLASSES:
        raise PackageValidationError(
            "invalid_manifest",
            f"permission_class must be one of {sorted(ALLOWED_PERMISSION_CLASSES)} — writes/external "
            "transmission need HITL wiring not yet built (see docs/mcp/MCP_ARCHITECTURE.md)",
        )
    if len(description) > _MAX_DESCRIPTION_CHARS:
        raise PackageValidationError("invalid_manifest", f"description exceeds {_MAX_DESCRIPTION_CHARS} chars")
    if not source_code.strip():
        raise PackageValidationError("invalid_manifest", "source_code is empty")
    if len(source_code) > get_settings().mcp_max_source_chars:
        raise PackageValidationError(
            "invalid_manifest", f"source_code exceeds {get_settings().mcp_max_source_chars} chars",
        )
    duplicate = (
        session.query(McpPackage)
        .filter(McpPackage.server_id == server_id, McpPackage.version == version)
        .first()
    )
    if duplicate is not None:
        raise PackageValidationError(
            "invalid_manifest", f"{server_id}@{version} was already submitted — bump the version to resubmit",
        )


def _check_namespace_collision(session: Session, *, server_id: str, namespace: str) -> None:
    for server in load_servers():
        if server.namespace == namespace and server.server_id != server_id:
            raise PackageValidationError(
                "namespace_conflict", f"namespace '{namespace}' is used by reviewed server '{server.server_id}'",
            )
    clash = (
        session.query(McpPackage)
        .filter(McpPackage.namespace == namespace, McpPackage.server_id != server_id,
                McpPackage.status.in_(("approved", "enabled")))
        .first()
    )
    if clash is not None:
        raise PackageValidationError(
            "namespace_conflict",
            f"namespace '{namespace}' is used by package '{clash.server_id}' (status: {clash.status})",
        )


def _discover_and_validate_schemas(script: Path, cwd: Path, *, server_id: str, namespace: str) -> list[dict]:
    settings = get_settings()
    try:
        raw_tools = stdio.list_tools_at_path(script, cwd, timeout=settings.mcp_validation_timeout_seconds)
    except Exception as exc:
        raise PackageValidationError("discovery_failed", f"{type(exc).__name__}: {exc}") from exc
    if not raw_tools:
        raise PackageValidationError("discovery_failed", "package exposes no tools")

    # schema-conversion naming only — never used to execute anything; actual
    # execution always goes through an 'enabled' McpPackage row via stdio.py's
    # pkg: entrypoint resolution, which re-checks approval and hash itself.
    placeholder = MCPServerSpec(
        server_id=server_id, version="", execution_target="local", transport="stdio",
        namespace=namespace, approval_status="submitted", enabled=False, entrypoint_key="",
    )
    discovered: list[dict] = []
    seen_names: set[str] = set()
    for raw in raw_tools:
        try:
            tool = to_mcp_tool(placeholder, raw)
        except Exception as exc:
            raise PackageValidationError("invalid_schema", f"{type(exc).__name__}: {exc}") from exc
        if tool.tool_name in seen_names:
            raise PackageValidationError("invalid_schema", f"duplicate tool name in package: {tool.tool_name}")
        seen_names.add(tool.tool_name)
        discovered.append({
            "name": tool.tool_name, "llm_name": tool.llm_name,
            "description": tool.description, "input_schema": tool.input_schema,
        })
    return discovered


def _run_smoke_test(script: Path, cwd: Path, smoke: dict) -> str | None:
    """Returns the tool's text result so the caller can apply the output
    contract to it; None when no smoke tool was declared."""
    tool_name = smoke.get("tool")
    if not tool_name:
        return None
    settings = get_settings()
    try:
        result = stdio.call_tool_at_path(
            script, cwd, tool_name, smoke.get("arguments", {}), timeout=settings.mcp_validation_timeout_seconds,
        )
    except Exception as exc:
        raise PackageValidationError("smoke_failed", f"{type(exc).__name__}: {exc}") from exc
    if bool(getattr(result, "is_error", getattr(result, "isError", False))):
        raise PackageValidationError("smoke_failed", "smoke tool call returned isError")
    content = getattr(result, "content", []) or []
    text = "\n".join(getattr(c, "text", "") for c in content if getattr(c, "type", "") == "text")
    expect_contains = smoke.get("expect_contains")
    if expect_contains and expect_contains not in text:
        raise PackageValidationError("smoke_failed", f"smoke result did not contain {expect_contains!r}")
    return text


def _check_contract(discovered: list[dict], smoke_text: str | None) -> list[str]:
    """Tool Contract (docs/mcp/TOOL_CONTRACT.md): input names/types the model
    can chain with the native actions, and the summary/data output shape the
    report path can fold in. Raises contract_violation with every finding at
    once so a developer fixes them in one round, not one per resubmission."""
    violations = check_schema_contract(discovered)
    if smoke_text is not None:
        violations += [f"output: {v}" for v in check_output_contract(smoke_text)]
    if violations:
        raise PackageValidationError("contract_violation", "; ".join(violations))
    return ["contract(schema): ok"] + (["contract(output): ok"] if smoke_text is not None else [])


# --- submission / revalidation -------------------------------------------


def submit_package(
    session: Session, *, server_id: str, version: str, owner: str = "", namespace: str | None = None,
    permission_class: str = "read_only", description: str = "", source_code: str, smoke: dict | None = None,
    manifest_extra: dict | None = None,
) -> McpPackage:
    """Always returns a row — validation failure is recorded as a status,
    not raised, so the caller sees the same shape (and validation_log)
    whether the submission passed or failed. `manifest_extra` carries the
    submission form's declarations (domain_category, tools) for review."""
    namespace = namespace or server_id
    log: list[str] = []
    manifest_json = json.dumps({"smoke": smoke, **(manifest_extra or {})}, ensure_ascii=False)

    def _failed(status: str, message: str) -> McpPackage:
        pkg = McpPackage(
            server_id=server_id, version=version, namespace=namespace, owner=owner,
            permission_class=permission_class, description=description,
            storage_dir=str(get_settings().mcp_packages_dir / server_id / version),
            manifest_json=manifest_json, status=status,
            validation_log="\n".join([*log, f"FAILED ({status}): {message}"]),
        )
        session.add(pkg)
        session.commit()
        return pkg

    try:
        _check_manifest(session, server_id=server_id, version=version, namespace=namespace,
                         permission_class=permission_class, description=description, source_code=source_code)
        log.append("manifest: ok")
        _check_namespace_collision(session, server_id=server_id, namespace=namespace)
        log.append("namespace: ok")
    except PackageValidationError as exc:
        return _failed(exc.status, str(exc))

    storage_dir = get_settings().mcp_packages_dir / server_id / version
    storage_dir.mkdir(parents=True, exist_ok=True)
    script = storage_dir / "server.py"
    script.write_text(source_code, encoding="utf-8")
    digest = hashlib.sha256(script.read_bytes()).hexdigest()
    log.append(f"stored: {script} sha256={digest[:12]}…")

    try:
        discovered = _discover_and_validate_schemas(script, storage_dir, server_id=server_id, namespace=namespace)
        log.append(f"discovery: {len(discovered)} tool(s) — " + ", ".join(t["name"] for t in discovered))
        smoke_text = None
        if smoke:
            smoke_text = _run_smoke_test(script, storage_dir, smoke)
            if smoke_text is not None:
                log.append(f"smoke: ok ({smoke.get('tool')})")
        log += _check_contract(discovered, smoke_text)
    except PackageValidationError as exc:
        return _failed(exc.status, str(exc))

    pkg = McpPackage(
        server_id=server_id, version=version, namespace=namespace, owner=owner,
        permission_class=permission_class, description=description,
        storage_dir=str(storage_dir), entrypoint_rel_path="server.py", sha256=digest,
        manifest_json=manifest_json, discovered_tools_json=json.dumps(discovered, ensure_ascii=False),
        status="validated", validated_at=_now(),
        validation_log="\n".join([*log, "result: validated"]),
    )
    session.add(pkg)
    session.commit()
    return pkg


def revalidate_package(session: Session, package_id: str) -> McpPackage:
    """Re-runs the hash + discovery checks against the file already on disk
    — does not re-check the manifest or namespace (those were fixed at
    submission). Useful before approving, or periodically to catch a file
    that was edited on disk after validation (reported as `hash_mismatch`)."""
    pkg = get_package(session, package_id)
    script = Path(pkg.storage_dir) / pkg.entrypoint_rel_path
    log = [pkg.validation_log, "--- revalidate ---"]

    def _failed(status: str, message: str) -> McpPackage:
        pkg.status = status
        pkg.validation_log = "\n".join([*log, f"FAILED ({status}): {message}"])
        session.commit()
        return pkg

    if not script.is_file():
        return _failed("discovery_failed", "stored entrypoint is missing on disk")
    digest = hashlib.sha256(script.read_bytes()).hexdigest()
    if pkg.sha256 and digest != pkg.sha256:
        return _failed("hash_mismatch", "stored file no longer matches its pinned hash")

    try:
        discovered = _discover_and_validate_schemas(
            script, Path(pkg.storage_dir), server_id=pkg.server_id, namespace=pkg.namespace,
        )
        log += _check_contract(discovered, None)
    except PackageValidationError as exc:
        return _failed(exc.status, str(exc))

    pkg.sha256 = digest
    pkg.discovered_tools_json = json.dumps(discovered, ensure_ascii=False)
    pkg.status = "validated"
    pkg.validated_at = _now()
    pkg.validation_log = "\n".join([*log, f"discovery: {len(discovered)} tool(s)", "result: validated"])
    session.commit()
    return pkg


# --- admin state transitions ---------------------------------------------


def get_package(session: Session, package_id: str) -> McpPackage:
    pkg = session.get(McpPackage, package_id)
    if pkg is None:
        raise PackageNotFoundError(f"No such package: {package_id}")
    return pkg


def list_packages(session: Session, server_id: str | None = None) -> list[McpPackage]:
    q = session.query(McpPackage)
    if server_id:
        q = q.filter(McpPackage.server_id == server_id)
    return q.order_by(McpPackage.submitted_at.desc()).all()


def approve_package(session: Session, package_id: str, approved_by: str = "") -> McpPackage:
    pkg = get_package(session, package_id)
    if pkg.status != "validated":
        raise PackageStateError(f"Package must be 'validated' to approve (current: {pkg.status})")
    pkg.status = "approved"
    pkg.approved_by = approved_by
    pkg.approved_at = _now()
    session.commit()
    return pkg


def reject_package(session: Session, package_id: str, reason: str = "") -> McpPackage:
    pkg = get_package(session, package_id)
    if pkg.status not in ("submitted", "validated", *_VALIDATION_FAILURE_STATUSES):
        raise PackageStateError(f"Package cannot be rejected from status '{pkg.status}'")
    pkg.status = "rejected"
    pkg.reject_reason = reason
    session.commit()
    return pkg


def enable_package(session: Session, package_id: str) -> McpPackage:
    """Only one version of a given server_id may be enabled at a time — the
    LLM tool list is namespaced by server, not by version, so two enabled
    versions would collide. Enabling one version demotes any other enabled
    version of the same server_id back to 'approved' (not disabled/rejected
    — it is still a good, approved build, just not the active one). Rolling
    back later is enabling that earlier version again: a status flip, no
    redeploy, no re-validation."""
    pkg = get_package(session, package_id)
    if pkg.status != "approved":
        raise PackageStateError(f"Package must be 'approved' to enable (current: {pkg.status})")
    try:
        _check_namespace_collision(session, server_id=pkg.server_id, namespace=pkg.namespace)
    except PackageValidationError as exc:
        raise PackageStateError(str(exc)) from exc

    others = (
        session.query(McpPackage)
        .filter(McpPackage.server_id == pkg.server_id, McpPackage.status == "enabled", McpPackage.id != pkg.id)
        .all()
    )
    for other in others:
        other.status = "approved"
    pkg.status = "enabled"
    pkg.enabled_at = _now()
    session.commit()
    return pkg


def disable_package(session: Session, package_id: str) -> McpPackage:
    """Kill switch — takes effect immediately on the next discover/dispatch
    (registry.load_enabled_packages() simply stops returning this row), no
    validation pipeline involved. Demotes to 'approved' rather than
    'rejected' so it can be re-enabled without starting over. A no-op (but
    not an error) when the package isn't currently enabled."""
    pkg = get_package(session, package_id)
    if pkg.status == "enabled":
        pkg.status = "approved"
        session.commit()
    return pkg


_VALIDATION_FAILURE_STATUSES = (
    "invalid_manifest", "namespace_conflict", "discovery_failed", "invalid_schema", "contract_violation",
    "smoke_failed", "hash_mismatch",
)
