"""Submit this kit's server.py + manifest.json to a Hub — the same
POST /mcp/packages/submit the web form uses, so the Hub's validation_log comes
back in the response. Runs the local validator first unless told not to."""

from __future__ import annotations

import argparse
import json
import urllib.error
import urllib.request

from . import validate

SUBMIT_FIELDS = ("server_id", "version", "owner", "namespace", "description", "domain_category", "tools", "smoke")


def bump_patch(version: str) -> str:
    parts = version.split(".")
    try:
        parts[-1] = str(int(parts[-1]) + 1)
    except ValueError:
        parts.append("1")
    return ".".join(parts)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m wati_kit submit")
    parser.add_argument("--hub", default="http://127.0.0.1:8000", help="Hub base URL")
    parser.add_argument("--bump", action="store_true", help="patch 버전 +1 후 제출 (같은 버전은 재제출 불가)")
    parser.add_argument("--skip-validate", action="store_true", help="로컬 검증 없이 바로 제출")
    args = parser.parse_args(argv)

    manifest = validate.load_manifest()
    if args.bump:
        manifest["version"] = bump_patch(str(manifest["version"]))
        validate.MANIFEST.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(f"version → {manifest['version']}")

    if not args.skip_validate:
        ok, log = validate.run()
        print("\n".join(log))
        if not ok:
            print("\n로컬 검증 실패 — 제출하지 않았습니다. 수정 후 다시 실행하세요.")
            return 1
        print()

    body = {k: manifest.get(k) for k in SUBMIT_FIELDS}
    body["permission_class"] = "read_only"
    body["source_code"] = validate.SERVER.read_text(encoding="utf-8")
    request = urllib.request.Request(
        f"{args.hub.rstrip('/')}/mcp/packages/submit", method="POST",
        data=json.dumps(body, ensure_ascii=False).encode("utf-8"),
        headers={"Content-Type": "application/json"},
    )
    try:
        with urllib.request.urlopen(request, timeout=300) as response:
            pkg = json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        print(f"Hub HTTP {exc.code}: {exc.read().decode('utf-8', errors='replace')[:800]}")
        return 1
    except urllib.error.URLError as exc:
        print(f"Hub에 연결할 수 없습니다 ({args.hub}): {exc.reason}")
        return 1

    print(f"Hub status: {pkg.get('status')}   package id: {pkg.get('id')}")
    print(pkg.get("validation_log", ""))
    if pkg.get("status") == "validated":
        print("\n제출 완료 — 관리자가 /mcp-packages 화면에서 승인·활성화하면 Hub tool 목록에 노출됩니다.")
        return 0
    return 1
