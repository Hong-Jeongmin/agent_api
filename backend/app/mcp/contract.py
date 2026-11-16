"""WATI Tool Contract v1 — the common form every submitted MCP package follows
(docs/mcp/TOOL_CONTRACT.md). Single source of truth for:

- the standard input vocabulary (same names the native tools and
  orchestrator/analysis_toolbox.py already use, so the model can chain a
  submitted tool with wafer_spatial_stats / site_correlation / ... without
  being taught a second naming scheme),
- the output shape every tool returns (mirrors ToolResult/SkillResult as the
  analysis loop already compresses them: summary + scalar data + <=5 rows),
- the server.py scaffold the submission form generates, including the data
  helpers that call the Hub's read-only /data API (a package never opens
  parquet/SQLite itself — MCP_ARCHITECTURE.md's no-arbitrary-path rule),
- the two contract checks packages.py runs during validation.

The frontend renders its form from contract_descriptor() and asks
render_scaffold() for code; it does not duplicate any of this."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

CONTRACT_VERSION = "v1"
# Bump when the developer kit's template files change (docs/mcp/TOOL_KIT.md);
# recorded in every kit's manifest.json so an old kit is recognizable on upload.
KIT_VERSION = "1.0.0"


def _load_vocab() -> tuple[list[str], list[dict[str, Any]]]:
    """Test item names and bin definitions. Inside the Hub they come from the
    simulation catalog (single source with the generated data and wiki). Inside
    a developer kit this very file is vendored byte-for-byte next to a
    contract_data.json snapshot and `simulation` is not importable — the
    snapshot is the fallback, so the kit's validator uses exactly this code."""
    try:
        from simulation.generator.catalog import BINS, TEST_ITEMS
        return ([t.test_name for t in TEST_ITEMS],
                [{"bin_no": b.bin_no, "bin_name": b.bin_name} for b in BINS])
    except ImportError:
        snapshot = json.loads(Path(__file__).with_name("contract_data.json").read_text(encoding="utf-8"))
        return list(snapshot["test_items"]), list(snapshot["bins"])


TEST_ITEM_NAMES, BIN_DEFS = _load_vocab()

SCALAR_TYPES = ("string", "integer", "number", "boolean")
_PY_TYPE = {"string": "str", "integer": "int", "number": "float", "boolean": "bool"}
_IDENT = re.compile(r"^[a-z][a-z0-9_]{0,63}$")

# Standard input vocabulary. `type` is the JSON-schema type the MCP server must
# expose for that name; a submitted tool that uses a standard name with a
# different type is a contract violation (the model would pass the wrong thing).
STANDARD_PARAMS: dict[str, dict[str, Any]] = {
    "lot_id": {"type": "string", "example": "ABC123",
               "description": "Lot 식별자. Lot 단위 분석 tool은 반드시 받는다."},
    "wafer_id": {"type": "string", "example": "ABC123_W01",
                 "description": "wafer 식별자 {lot}_W{2자리} (예 ABC123_W01). wafer_spatial_stats 결과의 값을 그대로 쓴다. "
                                "데이터 API는 짧은 형식(W01)도 받는다."},
    "test_name": {"type": "string", "example": "VTH_P1", "enum": list(TEST_ITEM_NAMES),
                  "description": "test item 이름. parametric_cpk/ontology_lookup과 같은 이름 체계."},
    "bin_no": {"type": "integer", "example": 7, "enum": [b["bin_no"] for b in BIN_DEFS],
               "description": "hard bin 번호(1~9). bin_pareto 결과의 top_bin_no와 호환."},
    "chip_id": {"type": "string", "example": "ABC123_W01_D-15_-4",
                "description": "die 식별자 {lot}_W{wafer 2자리}_D{x}_{y}. inspect_chip과 동일."},
    "site": {"type": "integer", "example": 3, "enum": [1, 2, 3, 4],
             "description": "probe site(1~4)."},
    "tester_id": {"type": "string", "example": "TESTER-03",
                  "description": "장비 식별자. tester_correlation 결과와 호환."},
    "date_from": {"type": "string", "example": "2026-07-01", "description": "기간 시작(YYYY-MM-DD)."},
    "date_to": {"type": "string", "example": "2026-07-31", "description": "기간 끝(YYYY-MM-DD)."},
    "query": {"type": "string", "example": "probe card 마모 기준", "description": "지식 검색 질의문."},
    "top_k": {"type": "integer", "example": 5, "description": "상위 n개."},
}

DOMAIN_CATEGORIES: dict[str, str] = {
    "yield": "수율",
    "bin": "Bin 분석",
    "parametric": "파라메트릭(측정값/Cpk)",
    "spatial": "공간 패턴 / wafer map",
    "equipment": "장비(tester / probe card)",
    "chip": "chip(die) 단위",
    "knowledge": "지식 / 문서 검색",
    "report": "리포트 / 요약",
}

OUTPUT_REQUIRED_KEYS = ("summary", "data")
OUTPUT_OPTIONAL_KEYS = ("table", "evidence", "confidence", "artifact")
OUTPUT_MAX_TABLE_ROWS = 5
CONFIDENCE_VALUES = ("high", "medium", "low")

# Data helpers inlined into every scaffold. (name, python signature, Hub endpoint)
DATA_HELPERS = (
    ("wati_die", "wati_die(lot_id, wafer_id=None) -> DataFrame", "GET /data/lots/{lot_id}/die?wafer_id="),
    ("wati_wafers", "wati_wafers(lot_id) -> DataFrame", "GET /data/lots/{lot_id}/wafers"),
    ("wati_bins", "wati_bins(lot_id) -> DataFrame", "GET /data/lots/{lot_id}/bins"),
    ("wati_ontology", "wati_ontology(test_name) -> dict", "GET /ontology/test-items/{test_name}"),
)


def contract_descriptor() -> dict[str, Any]:
    """Everything the submission form needs to render itself."""
    return {
        "version": CONTRACT_VERSION,
        "kit_version": KIT_VERSION,
        "params": [{"name": name, **meta} for name, meta in STANDARD_PARAMS.items()],
        "scalar_types": list(SCALAR_TYPES),
        "categories": [{"key": k, "label": v} for k, v in DOMAIN_CATEGORIES.items()],
        "output": {
            "required": list(OUTPUT_REQUIRED_KEYS),
            "optional": list(OUTPUT_OPTIONAL_KEYS),
            "max_table_rows": OUTPUT_MAX_TABLE_ROWS,
            "confidence": list(CONFIDENCE_VALUES),
        },
        "helpers": [{"name": n, "signature": s, "endpoint": e} for n, s, e in DATA_HELPERS],
        "test_items": list(TEST_ITEM_NAMES),
        "bins": list(BIN_DEFS),
    }


def example_arguments(input_schema: dict[str, Any]) -> dict[str, Any]:
    """Smoke-test arguments for a tool when none were declared: the contract's
    example value for every standard parameter, a typed placeholder for the
    rest. Only required params are filled (optionals keep their defaults).
    Used by the submission form and the kit's validator alike."""
    props = (input_schema or {}).get("properties") or {}
    required = set((input_schema or {}).get("required") or props.keys())
    out: dict[str, Any] = {}
    for name, prop in props.items():
        if name not in required:
            continue
        std = STANDARD_PARAMS.get(name)
        if std is not None:
            out[name] = std["example"]
            continue
        types = _json_types(prop)
        out[name] = ("sample" if "string" in types else True if "boolean" in types
                     else 1 if "integer" in types else 1.0)
    return out


# --- scaffold ---------------------------------------------------------------

_HELPER_BLOCK = '''
WATI_HUB_URL = os.environ.get("WATI_HUB_URL", "http://127.0.0.1:8000")


def _get(path: str):
    """GET {WATI_HUB_URL}{path} -> parsed JSON. Hub가 spawn 시 WATI_HUB_URL을 넘긴다."""
    with urllib.request.urlopen(f"{WATI_HUB_URL}{path}", timeout=30) as resp:
        return json.loads(resp.read().decode("utf-8"))


def wati_die(lot_id: str, wafer_id: str | None = None) -> pd.DataFrame:
    """Lot(또는 wafer 하나)의 die 단위 데이터. 컬럼: lot_id, wafer_id, wafer_no, chip_id, die_x, die_y,
    site, tester_id, hard_bin, soft_bin, bin_name + test item 15개(VTH_N1 ... SPEED_BIN)."""
    q = f"?wafer_id={urllib.parse.quote(wafer_id)}" if wafer_id else ""
    return pd.DataFrame(_get(f"/data/lots/{urllib.parse.quote(lot_id)}/die{q}"))


def wati_wafers(lot_id: str) -> pd.DataFrame:
    """Lot의 wafer 요약(total_die, pass_die, fail_die, yield_pct, tester_id)."""
    return pd.DataFrame(_get(f"/data/lots/{urllib.parse.quote(lot_id)}/wafers"))


def wati_bins(lot_id: str) -> pd.DataFrame:
    """Lot의 wafer x bin 집계(die_count)."""
    return pd.DataFrame(_get(f"/data/lots/{urllib.parse.quote(lot_id)}/bins"))


def wati_ontology(test_name: str) -> dict:
    """test item 정의/메커니즘/연관 Bin(Test Item Ontology)."""
    return _get(f"/ontology/test-items/{urllib.parse.quote(test_name)}")


def wati_result(summary: str, data: dict, table=None, evidence=None, confidence: str = "medium") -> str:
    """모든 tool은 이 함수의 반환값(JSON 문자열)을 그대로 return 한다.
    summary: 한국어 1~2문장, 수치는 data에서만 인용. table: 최대 5행(LLM 컨텍스트 보호)."""
    if table is not None and hasattr(table, "to_dict"):
        table = table.head(5).to_dict(orient="records")
    return json.dumps({
        "summary": summary,
        "data": data,
        "table": (table or [])[:5],
        "evidence": evidence or [],
        "confidence": confidence,
        "artifact": None,
    }, ensure_ascii=False, default=str)
'''


def _normalize_tools(tools: list[dict]) -> list[dict]:
    if not tools:
        raise ValueError("tools must contain at least one tool declaration")
    seen: set[str] = set()
    out: list[dict] = []
    for raw in tools:
        name = str(raw.get("name", "")).strip()
        if not _IDENT.fullmatch(name):
            raise ValueError(f"tool name must be a lowercase identifier: {name!r}")
        if name in seen:
            raise ValueError(f"duplicate tool name: {name}")
        seen.add(name)
        params: list[dict] = []
        pseen: set[str] = set()
        for p in raw.get("params", []) or []:
            pname = str(p.get("name", "")).strip()
            if not _IDENT.fullmatch(pname):
                raise ValueError(f"param name must be a lowercase identifier: {pname!r} (tool {name})")
            if pname in pseen:
                raise ValueError(f"duplicate param {pname} in tool {name}")
            pseen.add(pname)
            std = STANDARD_PARAMS.get(pname)
            ptype = std["type"] if std else str(p.get("type", "string"))
            if ptype not in SCALAR_TYPES:
                raise ValueError(f"param {pname} type must be one of {SCALAR_TYPES}")
            params.append({"name": pname, "type": ptype, "required": bool(p.get("required", True)),
                           "description": (std or {}).get("description") or str(p.get("description", ""))})
        out.append({
            "name": name,
            "description": str(raw.get("description", "")).strip() or f"{name} 분석",
            "params": params,
            "category": str(raw.get("category", "")),
            "finding_key": str(raw.get("finding_key", "")) or f"{raw.get('category', 'custom')}_{name}",
        })
    return out


def _signature(params: list[dict]) -> str:
    required = [p for p in params if p["required"]]
    optional = [p for p in params if not p["required"]]
    parts = [f"{p['name']}: {_PY_TYPE[p['type']]}" for p in required]
    parts += [f"{p['name']}: {_PY_TYPE[p['type']]} | None = None" for p in optional]
    return ", ".join(parts)


def _body_hint(params: list[dict]) -> list[str]:
    names = {p["name"] for p in params}
    lines: list[str] = []
    if "lot_id" in names:
        lines.append("    df = wati_die(lot_id, wafer_id)" if "wafer_id" in names else "    df = wati_die(lot_id)")
        lines.append("    # TODO: 계산 — 예) edge = df[(df.die_x**2 + df.die_y**2) > r2]")
        lines.append("    data = {\"die_count\": int(len(df))}")
        lines.append("    return wati_result(")
        lines.append("        summary=f\"{lot_id}: {len(df):,} die 분석\",  # TODO: 한국어 1~2문장, 수치는 data에서만")
        lines.append("        data=data,")
        lines.append("        table=df.head(5),")
        lines.append("    )")
    else:
        lines.append("    # TODO: 계산")
        lines.append("    data = {}")
        lines.append("    return wati_result(summary=\"TODO: 한국어 1~2문장\", data=data)")
    return lines


def render_scaffold(*, server_id: str, version: str, description: str, domain_category: str,
                    tools: list[dict]) -> str:
    """Generate a contract-compliant server.py. Developers fill in the TODO
    bodies only; helpers and the wati_result return shape are the contract."""
    if domain_category and domain_category not in DOMAIN_CATEGORIES:
        raise ValueError(f"domain_category must be one of {sorted(DOMAIN_CATEGORIES)}")
    decls = _normalize_tools(tools)
    lines: list[str] = [
        f"# WATI Tool Contract {CONTRACT_VERSION} — 생성된 스캐폴드. 아래 TODO만 채우세요.",
        "# 헬퍼(wati_*)와 wati_result 반환 형식은 수정하지 마세요 — 제출 시 검증기가 확인합니다.",
        f"# server_id={server_id} version={version} category={domain_category or '-'}",
        "import json",
        "import os",
        "import urllib.parse",
        "import urllib.request",
        "",
        "import pandas as pd",
        "from mcp.server import MCPServer",
        _HELPER_BLOCK.rstrip("\n"),
        "",
        "",
        f"mcp = MCPServer({json.dumps(server_id)}, version={json.dumps(version)})",
        f"# {description}" if description else "",
    ]
    for d in decls:
        lines += [
            "",
            "",
            "@mcp.tool()",
            f"def {d['name']}({_signature(d['params'])}) -> str:",
            f"    \"\"\"{d['description']}\"\"\"",
            *_body_hint(d["params"]),
        ]
    lines += ["", "", 'if __name__ == "__main__":', '    mcp.run(transport="stdio")', ""]
    return "\n".join(line for line in lines if line is not None)


# --- validation checks (used by packages.py) ----------------------------------


def _raw_types(prop: Any) -> set[str]:
    if not isinstance(prop, dict):
        return {"<invalid>"}
    types: set[str] = set()
    t = prop.get("type")
    if isinstance(t, str):
        types.add(t)
    elif isinstance(t, list):
        types.update(x for x in t if isinstance(x, str))
    for alt in prop.get("anyOf", []) or prop.get("oneOf", []) or []:
        types |= _raw_types(alt)
    return types


def _json_types(prop: Any) -> set[str]:
    """Types a JSON-schema property admits, ignoring null (Optional params):
    `str | None` arrives as anyOf[string, null] or type [string, null]."""
    types = _raw_types(prop) - {"null"}
    return types or {"<untyped>"}


def check_schema_contract(discovered_tools: list[dict]) -> list[str]:
    """discovered_tools: [{name, input_schema, ...}] as packages.py records them."""
    violations: list[str] = []
    for tool in discovered_tools:
        name = tool.get("name", "?")
        props = (tool.get("input_schema") or {}).get("properties") or {}
        for pname, prop in props.items():
            types = _json_types(prop)
            std = STANDARD_PARAMS.get(pname)
            if std is not None:
                if types != {std["type"]}:
                    violations.append(
                        f"{name}.{pname}: standard param must be {std['type']}, got {sorted(types)}")
                continue
            bad = types - set(SCALAR_TYPES)
            if bad:
                violations.append(
                    f"{name}.{pname}: non-standard params must be scalar {SCALAR_TYPES}, got {sorted(bad)}")
    return violations


def check_output_contract(result_text: str) -> list[str]:
    violations: list[str] = []
    try:
        payload = json.loads(result_text)
    except (TypeError, ValueError):
        return ["result is not a JSON object (return wati_result(...))"]
    if not isinstance(payload, dict):
        return ["result JSON must be an object"]
    summary = payload.get("summary")
    if not isinstance(summary, str) or not summary.strip():
        violations.append("'summary' (non-empty string) is required")
    if not isinstance(payload.get("data"), dict):
        violations.append("'data' (object of scalar values) is required")
    table = payload.get("table")
    if table is not None:
        if not isinstance(table, list):
            violations.append("'table' must be a list of row objects")
        elif len(table) > OUTPUT_MAX_TABLE_ROWS:
            violations.append(f"'table' must have at most {OUTPUT_MAX_TABLE_ROWS} rows (got {len(table)})")
    confidence = payload.get("confidence")
    if confidence is not None and confidence not in CONFIDENCE_VALUES:
        violations.append(f"'confidence' must be one of {CONFIDENCE_VALUES}")
    return violations
