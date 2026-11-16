"""Build the developer kit zip (docs/mcp/TOOL_KIT.md) and read one back on
upload. The kit is a *development envelope* around the same single-file
package the Hub registers: manifest.json + server.py are what gets submitted;
everything else (the vendored contract, validator, mock Hub, fixtures, tests,
LLM instructions) exists so a developer — or the LLM they drive — can reach a
passing submission without a Hub."""

from __future__ import annotations

import io
import json
import zipfile
from pathlib import Path
from typing import Any

from backend.app.mcp import contract as contract_module
from backend.app.mcp.contract import (
    CONTRACT_VERSION,
    KIT_VERSION,
    STANDARD_PARAMS,
    contract_descriptor,
    render_scaffold,
)
from backend.app.tools.base import ToolContext
from backend.app.tools.ontology_tools import run as ontology_lookup
from backend.app.tools.stdf_tools import load_lot_die_data
from backend.app.tools.yield_db_tools import read_lot_tables

TEMPLATE_DIR = Path(__file__).with_name("kit_template")
FIXTURE_LOT = "ABC123"  # the 정답 시나리오 lot — edge/site-3,4 Bin 7, VTH_P1 drift
MAX_MEMBER_BYTES = 2_000_000
MAX_KIT_UPLOAD_BYTES = 50_000_000

EXAMPLE_TOOL: dict[str, Any] = {
    "name": "example_tool",
    "description": "Lot(또는 wafer 하나)의 die 수와 불량률을 요약. 키트 동작 확인용 예시 — 자기 tool로 바꾸세요.",
    "params": [{"name": "lot_id", "type": "string", "required": True},
               {"name": "wafer_id", "type": "string", "required": False}],
}


def _template_files():
    for path in sorted(TEMPLATE_DIR.rglob("*")):
        if path.is_file() and "__pycache__" not in path.parts:
            yield path.relative_to(TEMPLATE_DIR).as_posix(), path.read_bytes()


def _fixtures() -> dict[str, bytes]:
    die = load_lot_die_data(FIXTURE_LOT)
    buf = io.BytesIO()
    die.to_parquet(buf, index=False)
    tables = read_lot_tables(FIXTURE_LOT)
    ctx = ToolContext(session=None, thread_id="", turn_id="", step_index=0)
    ontology = {name: ontology_lookup(ctx, test_name=name).data for name in contract_module.TEST_ITEM_NAMES}
    return {
        f"fixtures/{FIXTURE_LOT}.die.parquet": buf.getvalue(),
        f"fixtures/{FIXTURE_LOT}.wafers.json": tables["wafers"].to_json(orient="records").encode("utf-8"),
        f"fixtures/{FIXTURE_LOT}.bins.json": tables["bins"].to_json(orient="records").encode("utf-8"),
        "fixtures/ontology.json": json.dumps(ontology, ensure_ascii=False, default=str).encode("utf-8"),
    }


def default_smoke(tool: dict[str, Any]) -> dict[str, Any]:
    """Contract example values for the tool's required params, `summary` expected in the output."""
    arguments = {}
    for p in tool.get("params", []):
        if not p.get("required", True):
            continue
        std = STANDARD_PARAMS.get(p["name"])
        if std is not None:
            arguments[p["name"]] = std["example"]
        else:
            arguments[p["name"]] = {"string": "sample", "integer": 1, "number": 1.0, "boolean": True}.get(p.get("type", "string"), "sample")
    return {"tool": tool["name"], "arguments": arguments, "expect_contains": "summary"}


def kit_filename(server_id: str, version: str) -> str:
    return f"wati-tool-kit-{server_id}-{version}.zip"


def build_kit(*, server_id: str, version: str, owner: str = "", namespace: str | None = None,
              description: str = "", domain_category: str = "", tools: list[dict] | None = None,
              smoke: dict | None = None) -> bytes:
    declared = tools or [EXAMPLE_TOOL]
    source = render_scaffold(server_id=server_id, version=version, description=description,
                             domain_category=domain_category, tools=declared)  # ValueError -> 400 upstream
    manifest = {
        "contract_version": CONTRACT_VERSION,
        "kit_version": KIT_VERSION,
        "server_id": server_id,
        "version": version,
        "owner": owner,
        "namespace": namespace or server_id,
        "description": description,
        "domain_category": domain_category,
        "permission_class": "read_only",
        "tools": declared,
        "smoke": smoke or default_smoke(declared[0]),
    }
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        for rel, data in _template_files():
            zf.writestr(rel, data)
        zf.writestr("AGENTS.md", (TEMPLATE_DIR / "CLAUDE.md").read_bytes())  # same instructions for non-Claude agents
        zf.writestr("manifest.json", json.dumps(manifest, ensure_ascii=False, indent=2) + "\n")
        zf.writestr("server.py", source)
        zf.writestr("wati_kit/contract.py", Path(contract_module.__file__).read_bytes())
        zf.writestr("wati_kit/contract_data.json", json.dumps(contract_descriptor(), ensure_ascii=False, indent=2))
        for rel, data in _fixtures().items():
            zf.writestr(rel, data)
    return buf.getvalue()


def read_kit_submission(zip_bytes: bytes) -> tuple[dict[str, Any], str]:
    """Only manifest.json and server.py are read — at the top level or under a
    single root folder (how most zip tools wrap a directory). Nothing is
    extracted to disk, so archive paths cannot escape anywhere."""
    try:
        zf = zipfile.ZipFile(io.BytesIO(zip_bytes))
    except zipfile.BadZipFile as exc:
        raise ValueError("uploaded file is not a zip archive") from exc
    names = zf.namelist()

    def member(target: str) -> str:
        candidates = [n for n in names if n == target or (n.count("/") == 1 and n.endswith("/" + target))]
        if not candidates:
            raise ValueError(f"{target} not found in the kit zip (expected at top level or one folder down)")
        info = zf.getinfo(candidates[0])
        if info.file_size > MAX_MEMBER_BYTES:
            raise ValueError(f"{target} exceeds {MAX_MEMBER_BYTES:,} bytes")
        return zf.read(candidates[0]).decode("utf-8")

    manifest = json.loads(member("manifest.json"))
    if not isinstance(manifest, dict):
        raise ValueError("manifest.json must be a JSON object")
    if manifest.get("contract_version") != CONTRACT_VERSION:
        raise ValueError(f"kit contract_version {manifest.get('contract_version')!r} is not {CONTRACT_VERSION} — "
                         "download a fresh kit from /mcp-packages")
    return manifest, member("server.py")
