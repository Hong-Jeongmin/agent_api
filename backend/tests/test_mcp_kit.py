"""Developer kit (docs/mcp/TOOL_KIT.md): the zip the Hub builds really works
as a standalone folder — its vendored contract imports without `simulation`,
`python -m wati_kit validate` passes against the mock Hub + fixtures with the
untouched scaffold, `python -m wati_kit test` passes, and uploading the same
zip back registers a validated package."""

from __future__ import annotations

import io
import json
import os
import subprocess
import sys
import zipfile
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from backend.app.api.deps import get_db
from backend.app.core.config import get_settings
from backend.app.main import app
from backend.app.mcp import contract as contract_module
from backend.app.mcp.kit import build_kit, read_kit_submission

DECL = {"server_id": "edge_ring", "version": "1.0.0", "owner": "kim", "domain_category": "spatial",
        "description": "edge ring", "tools": [{"name": "edge_ring_ratio", "description": "edge ring 불량률 vs 중심",
                                               "params": [{"name": "lot_id"}, {"name": "wafer_id", "required": False}]}]}


@pytest.fixture(autouse=True)
def _isolated_packages_dir(tmp_path, monkeypatch):
    monkeypatch.setattr(get_settings(), "mcp_packages_dir", tmp_path / "mcp_packages")
    yield


@pytest.fixture(scope="module")
def kit_zip() -> bytes:
    return build_kit(**DECL)


@pytest.fixture()
def kit_dir(kit_zip, tmp_path) -> Path:
    target = tmp_path / "kit"
    zipfile.ZipFile(io.BytesIO(kit_zip)).extractall(target)
    return target


def _kit_env() -> dict[str, str]:
    # a developer's machine: no repo on the path, no PYTHONPATH
    env = {k: os.environ[k] for k in ("PATH", "HOME", "SYSTEMROOT", "TEMP", "TMP", "LANG", "LC_ALL") if k in os.environ}
    return env


def test_kit_contents_and_vendored_contract_is_byte_identical(kit_zip):
    names = set(zipfile.ZipFile(io.BytesIO(kit_zip)).namelist())
    assert {"CLAUDE.md", "AGENTS.md", "README.md", "manifest.json", "server.py", "requirements.txt",
            "wati_kit/__init__.py", "wati_kit/__main__.py", "wati_kit/contract.py", "wati_kit/contract_data.json",
            "wati_kit/validate.py", "wati_kit/mock_hub.py", "wati_kit/submit.py",
            "tests/test_tool.py", "tests/conftest.py",
            "fixtures/ABC123.die.parquet", "fixtures/ABC123.wafers.json", "fixtures/ABC123.bins.json",
            "fixtures/ontology.json"} <= names
    zf = zipfile.ZipFile(io.BytesIO(kit_zip))
    assert zf.read("wati_kit/contract.py") == Path(contract_module.__file__).read_bytes()
    assert zf.read("AGENTS.md") == zf.read("CLAUDE.md")
    manifest = json.loads(zf.read("manifest.json"))
    assert manifest["contract_version"] == "v1" and manifest["tools"][0]["name"] == "edge_ring_ratio"
    assert manifest["smoke"]["arguments"] == {"lot_id": "ABC123"}  # wafer_id optional -> not pre-filled
    compile(zf.read("server.py"), "server.py", "exec")


def test_vendored_contract_imports_without_simulation(kit_dir):
    code = ("import wati_kit.contract as c; "
            "print(len(c.STANDARD_PARAMS['test_name']['enum']), c.CONTRACT_VERSION)")
    proc = subprocess.run([sys.executable, "-c", code], cwd=kit_dir, env=_kit_env(), capture_output=True, text=True, timeout=60)
    assert proc.returncode == 0, proc.stderr
    assert proc.stdout.strip() == "15 v1"


def test_kit_validate_passes_on_the_untouched_scaffold(kit_dir):
    """The scaffold's default TODO body calls wati_die(), so this exercises the
    mock Hub + parquet fixture path end to end, exactly as a developer's first
    `validate` run would."""
    proc = subprocess.run([sys.executable, "-m", "wati_kit", "validate"], cwd=kit_dir, env=_kit_env(),
                          capture_output=True, text=True, timeout=180)
    assert proc.returncode == 0, proc.stdout + proc.stderr
    for line in ("mock hub", "discovery: 1 tool(s) — edge_ring_ratio", "contract(schema): ok",
                 "smoke: ok (edge_ring_ratio", "contract(output): ok", "result: validated"):
        assert line in proc.stdout, proc.stdout


def test_kit_tests_pass(kit_dir):
    proc = subprocess.run([sys.executable, "-m", "wati_kit", "test"], cwd=kit_dir, env=_kit_env(),
                          capture_output=True, text=True, timeout=180)
    assert proc.returncode == 0, proc.stdout + proc.stderr


def test_kit_validate_reports_contract_violation_like_the_hub(kit_dir):
    """The manifest's default smoke.expect_contains is "summary", so a reply
    missing that substring fails *earlier*, as smoke_failed — exactly what
    the Hub's packages.py does too (its smoke check runs before the output
    contract check). To reach contract_violation the broken reply must still
    contain "summary" while violating the shape (no 'data', bad 'confidence')."""
    server = kit_dir / "server.py"
    src = server.read_text(encoding="utf-8").replace(
        "    return wati_result(\n",
        "    return json.dumps({\"summary\": \"ok\", \"confidence\": \"sure\"})\n    return wati_result(\n", 1)
    server.write_text(src, encoding="utf-8")
    proc = subprocess.run([sys.executable, "-m", "wati_kit", "validate"], cwd=kit_dir, env=_kit_env(),
                          capture_output=True, text=True, timeout=180)
    assert proc.returncode == 1
    assert "FAILED (contract_violation)" in proc.stdout
    assert "'data'" in proc.stdout and "confidence" in proc.stdout


def test_upload_kit_zip_registers_a_validated_package(session, kit_zip):
    app.dependency_overrides[get_db] = lambda: session
    try:
        with TestClient(app) as client:
            resp = client.post("/mcp/packages/submit-kit", files={"file": ("kit.zip", kit_zip, "application/zip")})
            assert resp.status_code == 200, resp.text
            body = resp.json()
            assert body["status"] == "validated", body["validation_log"]
            assert body["domain_category"] == "spatial"
            assert body["declared_tools"][0]["name"] == "edge_ring_ratio"

            # the download endpoint returns the same kind of zip
            dl = client.post("/mcp/packages/kit", json={"server_id": "blank_kit", "version": "0.1.0"})
            assert dl.status_code == 200 and dl.headers["content-type"].startswith("application/zip")
            assert "wati-tool-kit-blank_kit-0.1.0.zip" in dl.headers["content-disposition"]
            manifest = json.loads(zipfile.ZipFile(io.BytesIO(dl.content)).read("manifest.json"))
            assert manifest["tools"][0]["name"] == "example_tool"  # blank kit gets the example tool
    finally:
        app.dependency_overrides.clear()


def test_upload_rejects_non_kits(session):
    app.dependency_overrides[get_db] = lambda: session
    try:
        with TestClient(app) as client:
            assert client.post("/mcp/packages/submit-kit", files={"file": ("x.zip", b"not a zip", "application/zip")}).status_code == 400

            buf = io.BytesIO()
            with zipfile.ZipFile(buf, "w") as zf:
                zf.writestr("server.py", "print(1)")
            assert client.post("/mcp/packages/submit-kit", files={"file": ("x.zip", buf.getvalue(), "application/zip")}).status_code == 400

            buf = io.BytesIO()
            with zipfile.ZipFile(buf, "w") as zf:
                zf.writestr("manifest.json", json.dumps({"contract_version": "v0", "server_id": "a", "version": "1"}))
                zf.writestr("server.py", "print(1)")
            resp = client.post("/mcp/packages/submit-kit", files={"file": ("x.zip", buf.getvalue(), "application/zip")})
            assert resp.status_code == 400 and "contract_version" in resp.json()["detail"]
    finally:
        app.dependency_overrides.clear()


def test_read_kit_submission_accepts_one_root_folder():
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr("my-kit/manifest.json", json.dumps({"contract_version": "v1", "server_id": "a", "version": "1"}))
        zf.writestr("my-kit/server.py", "print(1)")
    manifest, source = read_kit_submission(buf.getvalue())
    assert manifest["server_id"] == "a" and source == "print(1)"
