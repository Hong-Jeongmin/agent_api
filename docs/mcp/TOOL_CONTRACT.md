# WATI Tool Contract v1 — the common form for submitted MCP packages

Every package submitted through `/mcp-packages` (`PACKAGE_SUBMISSION.md`) does wafer-test work: similar
tools with different internals. Without a shared contract each submitter would pick their own input
names, output shape, and way of reading Lot data — and then (a) the model could not chain a submitted
tool with the native analysis actions, (b) the report path could not fold its result in, and (c) an admin
would review a different shape every time. This document is that contract. Its single source of truth
is `backend/app/mcp/contract.py`; the submission form renders itself from `GET /mcp/packages/contract`
and generates code with `POST /mcp/packages/scaffold`, so nothing here is duplicated in the frontend.
`TOOL_KIT.md` covers the offline alternative — a `.zip` a developer can hand to an LLM and validate with
no Hub running, built around this exact same contract (the zip vendors this file byte-for-byte).

## 1. Input vocabulary (`STANDARD_PARAMS`)

These are the names the native tools (`backend/app/tools/*.py`) and the analysis loop
(`orchestrator/analysis_toolbox.py`) already use. A submitted tool that takes one of them **must** expose
that JSON-schema type; a different type is a `contract_violation` because the model would pass the wrong
thing when chaining (e.g. feeding `wafer_spatial_stats`' `worst_wafer_id` into your `wafer_id`).

| name | type | example | meaning |
|---|---|---|---|
| `lot_id` | string | `ABC123` | Lot. Lot-scoped tools must take it |
| `wafer_id` | string | `ABC123_W01` | wafer, lot-prefixed `{lot}_W{nn}` — the exact value `wafer_spatial_stats` returns; the data API also accepts the short `W01` |
| `test_name` | string (enum: the 15 test items) | `VTH_P1` | test item — same names as `parametric_cpk`/`ontology_lookup` |
| `bin_no` | integer (1–9) | `7` | hard bin — compatible with `bin_pareto`'s `top_bin_no` |
| `chip_id` | string | `ABC123_W01_D-15_-4` | die — same as `inspect_chip` |
| `site` | integer (1–4) | `3` | probe site |
| `tester_id` | string | `TESTER-03` | tester — compatible with `tester_correlation` |
| `date_from` / `date_to` | string (YYYY-MM-DD) | | period |
| `query` | string | | knowledge-search query |
| `top_k` | integer | `5` | top-n |

Any **other** parameter is allowed but must be scalar (`string | integer | number | boolean`). Objects,
arrays and DataFrames are rejected: the model has to be able to fill every parameter from a chat turn.
`Optional[...]` (`str | None = None`) is fine — null is ignored when checking the type.

## 2. Output shape (`OUTPUT_SCHEMA`)

Every tool returns the JSON string produced by the scaffold's `wati_result(...)`:

```json
{"summary": "한국어 1~2문장. 수치는 data에서만 인용.",
 "data": {"edge_fail_pct": 18.2, "center_fail_pct": 3.1},
 "table": [{"wafer_id": "W01", "...": "..."}],
 "evidence": ["edge 영역 die 1,240개 중 226개 fail"],
 "confidence": "high | medium | low",
 "artifact": null}
```

`summary` (non-empty string) and `data` (object) are **required**; the validator checks them on the smoke
call's result. `table` is capped at 5 rows (LLM context), `confidence` defaults to `medium`, `artifact` is
always `null` for now (file output is deferred). This mirrors how the loop already compresses native
results: `_skill_summary` (summary + scalar `data`) and `_records(df, 5)`.

## 3. Categories (`DOMAIN_CATEGORIES`) and `finding_key`

`yield` · `bin` · `parametric` · `spatial` (wafer map) · `equipment` (tester / probe card) · `chip` ·
`knowledge` · `report`. Each declared tool carries a `finding_key` (default `{category}_{tool}`); it is
stored in the manifest today and is the hook for folding a package's result into
`AnalysisToolbox.findings` / the Smart Report later (deferred — see §7).

## 4. Data access — the only way a package reads Lot data

A package never opens parquet or SQLite (MCP_ARCHITECTURE.md: no arbitrary paths/environment). The
scaffold inlines helpers that call the Hub's read-only `/data` API, using the `WATI_HUB_URL` the Hub itself
puts in the subprocess environment (`backend/app/mcp/stdio.py::_spawn_env`, from `Settings.hub_public_url`):

| helper | Hub endpoint | returns |
|---|---|---|
| `wati_die(lot_id, wafer_id=None)` | `GET /data/lots/{lot_id}/die?wafer_id=` | DataFrame: `lot_id, wafer_id, wafer_no, chip_id, die_x, die_y, site, tester_id, hard_bin, soft_bin, bin_name` + 15 test-item columns |
| `wati_wafers(lot_id)` | `GET /data/lots/{lot_id}/wafers` | DataFrame: `total_die, pass_die, fail_die, yield_pct, tester_id` per wafer |
| `wati_bins(lot_id)` | `GET /data/lots/{lot_id}/bins` | DataFrame: wafer × bin `die_count` |
| `wati_ontology(test_name)` | `GET /ontology/test-items/{name}` | dict: definition, mechanism, limits, related bins |

These raw reads are not recorded as Runs/Artifacts (same principle as `stdf.parse`: input data is not a
deliverable). When packages later run on a Local Runtime Agent (`LOCAL_AGENT_DESIGN.md`) the same helper
code works over the network — only `WATI_HUB_URL` changes. Scoped access tokens arrive with the user model.

## 5. The scaffold

`POST /mcp/packages/scaffold` with the form's declarations returns a `server.py` that already contains
the imports, `WATI_HUB_URL`, the four helpers, `wati_result`, the `MCPServer`, and one `@mcp.tool()` stub
per declared tool with the contract-correct signature (required params first, optionals as `| None = None`)
and the description as docstring (that docstring is what the model reads). The developer fills the `TODO`
bodies only — the header comment says so and the validator enforces it indirectly: wrong parameter types
or a non-contract return shape fail validation.

Example (what the form produces for `edge_ring_ratio(lot_id, wafer_id?, r_min?: number)`):

```python
@mcp.tool()
def edge_ring_ratio(lot_id: str, wafer_id: str | None = None, r_min: float | None = None) -> str:
    """wafer edge ring(반경 r_min 이상) 불량률을 중심부와 비교. edge 집중 불량 가설 검증용."""
    df = wati_die(lot_id, wafer_id)
    # TODO: 계산 — 예) edge = df[(df.die_x**2 + df.die_y**2) > r2]
    data = {"die_count": int(len(df))}
    return wati_result(summary=f"{lot_id}: {len(df):,} die 분석", data=data, table=df.head(5))
```

## 6. How validation enforces it (`packages.py`)

In addition to `PACKAGE_SUBMISSION.md`'s six steps, two contract checks run and fail with
`contract_violation`, reporting **every** finding at once so one resubmission fixes them all:

- **schema** (`check_schema_contract`, after discovery): standard names have the standard type; other
  params are scalar.
- **output** (`check_output_contract`, on the smoke call's text): JSON object with `summary` + `data`,
  `table` ≤ 5 rows, valid `confidence`. Only runs when a smoke test is declared — the form enables one by
  default and pre-fills arguments from the contract's example values (`lot_id=ABC123`, `wafer_id=ABC123_W01`, …).

`revalidate` re-applies the schema check (not the output check — it has no smoke arguments).

## 7. Deferred

- Folding results into `AnalysisToolbox.findings`/Smart Report via `finding_key` (stored only).
- `artifact` output (file writes from a package), multi-file packages, access tokens on `/data`.
- Running the smoke test against a real Local Runtime Agent before approval (`LOCAL_AGENT_DESIGN.md`).
