from __future__ import annotations

import json

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from fastapi.responses import Response
from pydantic import BaseModel
from sqlalchemy.orm import Session

from backend.app.api.deps import get_db
from backend.app.core.db import McpPackage
from backend.app.mcp import kit as kit_builder
from backend.app.mcp import packages as package_manager
from backend.app.mcp.contract import contract_descriptor, render_scaffold
from backend.app.mcp.registry import registry_snapshot

router = APIRouter(prefix="/mcp", tags=["mcp"])


@router.get("/servers")
def list_mcp_servers() -> list[dict]:
    """Approved MCP server registrations and their current discovery status."""
    return registry_snapshot()


@router.get("/tools")
def list_mcp_tools() -> list[dict]:
    """Tools discovered from enabled, approved MCP servers."""
    return [tool for server in registry_snapshot() if server["available"] for tool in server["tools"]]


# --- Package submission (docs/mcp/PACKAGE_SUBMISSION.md) --------------------
# A developer-facing, versioned counterpart to the static servers above.
# Submission and validation are self-service (no admin step); only
# approve/enable move a package into what GET /mcp/servers and /mcp/tools
# (and therefore the agentic loop) can see.


class SubmitPackageBody(BaseModel):
    server_id: str
    version: str
    owner: str = ""
    namespace: str | None = None
    permission_class: str = "read_only"
    description: str = ""
    source_code: str
    smoke: dict | None = None
    # Tool Contract form declarations (docs/mcp/TOOL_CONTRACT.md) — stored in
    # manifest_json for the review panel; the code itself is what gets validated.
    domain_category: str = ""
    tools: list[dict] = []


class ScaffoldBody(BaseModel):
    server_id: str
    version: str = "1.0.0"
    description: str = ""
    domain_category: str = ""
    tools: list[dict]


class KitBody(BaseModel):
    """Same declarations as ScaffoldBody, but tools may be empty (a blank
    kit gets an example tool) and the manifest also carries owner/smoke."""
    server_id: str
    version: str = "1.0.0"
    owner: str = ""
    namespace: str | None = None
    description: str = ""
    domain_category: str = ""
    tools: list[dict] = []
    smoke: dict | None = None


class ApprovePackageBody(BaseModel):
    approved_by: str = ""


class RejectPackageBody(BaseModel):
    reason: str = ""


def _package_dict(p: McpPackage, *, include_log: bool = False) -> dict:
    manifest = json.loads(p.manifest_json or "{}")
    out = {
        "id": p.id, "server_id": p.server_id, "version": p.version, "namespace": p.namespace,
        "owner": p.owner, "permission_class": p.permission_class, "description": p.description,
        "status": p.status, "sha256": p.sha256, "reject_reason": p.reject_reason,
        "approved_by": p.approved_by,
        "submitted_at": p.submitted_at.isoformat(),
        "validated_at": p.validated_at.isoformat() if p.validated_at else None,
        "approved_at": p.approved_at.isoformat() if p.approved_at else None,
        "enabled_at": p.enabled_at.isoformat() if p.enabled_at else None,
        "discovered_tools": json.loads(p.discovered_tools_json or "[]"),
        "domain_category": manifest.get("domain_category", ""),
        "declared_tools": manifest.get("tools", []),
    }
    if include_log:
        out["validation_log"] = p.validation_log
    return out


@router.get("/packages/contract")
def get_contract() -> dict:
    """The Tool Contract vocabulary the submission form renders itself from
    (docs/mcp/TOOL_CONTRACT.md): standard params, categories, output shape, helpers."""
    return contract_descriptor()


@router.post("/packages/scaffold")
def scaffold_package(body: ScaffoldBody) -> dict:
    """Generate a contract-compliant server.py from the form's declarations.
    Invalid declarations raise ValueError -> 400 via the global handler."""
    return {"source_code": render_scaffold(
        server_id=body.server_id, version=body.version, description=body.description,
        domain_category=body.domain_category, tools=body.tools,
    )}


@router.post("/packages/kit")
def download_kit(body: KitBody) -> Response:
    """Developer kit zip (docs/mcp/TOOL_KIT.md): manifest + contract-compliant
    server.py pre-filled from the declarations, the vendored contract and
    validator, a mock Hub with fixture data, tests, and CLAUDE.md/AGENTS.md."""
    data = kit_builder.build_kit(
        server_id=body.server_id, version=body.version, owner=body.owner, namespace=body.namespace,
        description=body.description, domain_category=body.domain_category, tools=body.tools, smoke=body.smoke,
    )
    filename = kit_builder.kit_filename(body.server_id, body.version)
    return Response(content=data, media_type="application/zip",
                    headers={"Content-Disposition": f'attachment; filename="{filename}"'})


@router.post("/packages/submit-kit")
def submit_kit(file: UploadFile = File(...), db: Session = Depends(get_db)) -> dict:
    """Upload a kit zip — only its manifest.json and server.py are read; the
    result is the same submission as POST /packages/submit.

    Deliberately a sync `def`: FastAPI runs sync routes in a thread pool, so
    the sync `asyncio.run()` calls inside submit_package's MCP spawn/discovery
    (stdio.py) get a thread with no running loop. An `async def` route runs on
    the main event loop instead, where asyncio.run() raises "cannot be called
    from a running event loop" — read the upload via UploadFile.file (the
    underlying sync SpooledTemporaryFile) rather than awaiting .read()."""
    raw = file.file.read()
    if len(raw) > kit_builder.MAX_KIT_UPLOAD_BYTES:
        raise HTTPException(413, f"kit zip exceeds {kit_builder.MAX_KIT_UPLOAD_BYTES:,} bytes")
    try:
        manifest, source_code = kit_builder.read_kit_submission(raw)
    except (ValueError, UnicodeDecodeError) as exc:
        raise HTTPException(400, str(exc)) from exc
    pkg = package_manager.submit_package(
        db, server_id=str(manifest.get("server_id", "")), version=str(manifest.get("version", "")),
        owner=str(manifest.get("owner", "")), namespace=manifest.get("namespace") or None,
        permission_class=str(manifest.get("permission_class", "read_only")),
        description=str(manifest.get("description", "")), source_code=source_code,
        smoke=manifest.get("smoke") if isinstance(manifest.get("smoke"), dict) else None,
        manifest_extra={"domain_category": manifest.get("domain_category", ""), "tools": manifest.get("tools", []),
                        "kit_version": manifest.get("kit_version", ""), "submitted_via": "kit_zip"},
    )
    return _package_dict(pkg, include_log=True)


@router.post("/packages/submit")
def submit_package(body: SubmitPackageBody, db: Session = Depends(get_db)) -> dict:
    """Synchronous — the response already carries the validation outcome
    (`status` + `validation_log`), so a developer never polls for a result."""
    pkg = package_manager.submit_package(
        db, server_id=body.server_id, version=body.version, owner=body.owner, namespace=body.namespace,
        permission_class=body.permission_class, description=body.description,
        source_code=body.source_code, smoke=body.smoke,
        manifest_extra={"domain_category": body.domain_category, "tools": body.tools},
    )
    return _package_dict(pkg, include_log=True)


@router.get("/packages")
def list_packages(server_id: str | None = None, db: Session = Depends(get_db)) -> list[dict]:
    return [_package_dict(p) for p in package_manager.list_packages(db, server_id)]


@router.get("/packages/{package_id}")
def get_package(package_id: str, db: Session = Depends(get_db)) -> dict:
    try:
        return _package_dict(package_manager.get_package(db, package_id), include_log=True)
    except package_manager.PackageNotFoundError as exc:
        raise HTTPException(404, str(exc)) from exc


@router.post("/packages/{package_id}/revalidate")
def revalidate_package(package_id: str, db: Session = Depends(get_db)) -> dict:
    try:
        return _package_dict(package_manager.revalidate_package(db, package_id), include_log=True)
    except package_manager.PackageNotFoundError as exc:
        raise HTTPException(404, str(exc)) from exc


@router.post("/packages/{package_id}/approve")
def approve_package(package_id: str, body: ApprovePackageBody, db: Session = Depends(get_db)) -> dict:
    try:
        return _package_dict(package_manager.approve_package(db, package_id, body.approved_by))
    except package_manager.PackageNotFoundError as exc:
        raise HTTPException(404, str(exc)) from exc
    except package_manager.PackageStateError as exc:
        raise HTTPException(409, str(exc)) from exc


@router.post("/packages/{package_id}/reject")
def reject_package(package_id: str, body: RejectPackageBody, db: Session = Depends(get_db)) -> dict:
    try:
        return _package_dict(package_manager.reject_package(db, package_id, body.reason))
    except package_manager.PackageNotFoundError as exc:
        raise HTTPException(404, str(exc)) from exc
    except package_manager.PackageStateError as exc:
        raise HTTPException(409, str(exc)) from exc


@router.post("/packages/{package_id}/enable")
def enable_package(package_id: str, db: Session = Depends(get_db)) -> dict:
    try:
        return _package_dict(package_manager.enable_package(db, package_id))
    except package_manager.PackageNotFoundError as exc:
        raise HTTPException(404, str(exc)) from exc
    except package_manager.PackageStateError as exc:
        raise HTTPException(409, str(exc)) from exc


@router.post("/packages/{package_id}/disable")
def disable_package(package_id: str, db: Session = Depends(get_db)) -> dict:
    try:
        return _package_dict(package_manager.disable_package(db, package_id))
    except package_manager.PackageNotFoundError as exc:
        raise HTTPException(404, str(exc)) from exc
