# WATI Tool Kit — the .zip developer envelope

`TOOL_CONTRACT.md` fixes what a submitted package must look like; this document covers *how a developer
gets there* when they want to work offline, in their own editor, with Claude Code or another LLM driving
the work — not in the `/mcp-packages` web form's textarea. `POST /mcp/packages/kit` returns a `.zip`
containing everything needed to develop and validate a package without a running Hub, and
`POST /mcp/packages/submit-kit` accepts that same zip back. **The submission itself never changes**:
Hub still registers exactly one `manifest.json` + one `server.py`, byte for byte what `POST
/mcp/packages/submit` already accepted. The zip is a development envelope around that, not a new package
format.

## Why a zip, and why it contains a validator and a mock Hub

A developer working with an LLM needs three things a web form's textarea can't give them: a folder the
LLM can read project instructions from (`CLAUDE.md`), a way to re-run the exact check the Hub will run
without waiting on a network round trip each time, and real data to develop against without a live Hub.
All three come from reusing what already exists rather than inventing a second contract:

- The validator (`wati_kit/validate.py`) duplicates `backend/app/mcp/stdio.py`'s spawn code (it cannot
  import the Hub) but calls the **vendored, byte-identical** `backend/app/mcp/contract.py` for the actual
  checks — `check_schema_contract`, `check_output_contract`. A kit that passes `validate` passes Hub
  submission, because it is the same contract code making the same calls.
- The mock Hub (`wati_kit/mock_hub.py`) serves the exact paths `GET /data/lots/{lot_id}/die|wafers|bins`
  and `GET /ontology/test-items/{name}` that `routes_data.py`/`routes_ontology.py` serve, from bundled
  `fixtures/` — one real Lot (`ABC123`, the project's answer scenario: Bin 7 concentrated at site 3/4 and
  the wafer edge, `VTH_P1` drift). The scaffold's helper functions (`wati_die`, …) don't know or care
  whether `WATI_HUB_URL` points at the mock or the real Hub.

## Contents

```
CLAUDE.md / AGENTS.md     # instructions for an LLM (or a person) working in this folder — read first
README.md                 # human quickstart (Korean)
manifest.json             # server_id, version, owner, namespace, description, domain_category,
                           # tools[] (name/description/params), smoke, contract_version, kit_version
server.py                 # THE SUBMISSION. Header helper block is fixed; fill in the # TODO bodies only
requirements.txt          # mcp==2.3.0, pandas, pyarrow, numpy, pytest — same pins as the Hub
wati_kit/                 # the harness — do not edit
  contract.py              # byte-for-byte copy of backend/app/mcp/contract.py
  contract_data.json       # contract_descriptor() snapshot — contract.py's fallback vocabulary source
                           # when `simulation` isn't importable (it never is inside a kit)
  validate.py              # Hub's validation steps 4–6b, reproduced; same log-line format
  mock_hub.py              # serves fixtures/ at the Hub's /data and /ontology paths
  submit.py                # POST {hub}/mcp/packages/submit; --bump patches the version
  __main__.py               # `python -m wati_kit {validate|test|submit|serve}`
fixtures/                 # ABC123 die-level parquet + wafer/bin summaries + full test-item ontology
tests/test_tool.py        # calls every declared tool once, asserts the contract, has a TODO for yours
```

## Developer workflow

```bash
unzip wati-tool-kit-edge_ring-1.0.0.zip && cd wati-tool-kit-edge_ring-1.0.0
python -m venv .venv && .venv/bin/pip install -r requirements.txt
python -m wati_kit validate                    # passes even on the untouched scaffold — confirms the setup
# point an LLM agent at this folder: "CLAUDE.md를 읽고 edge_ring_ratio를 구현해. validate와 test가 통과해야 해."
#   ... server.py's # TODO bodies get filled in ...
python -m wati_kit validate                    # same check Hub will run
python -m wati_kit test                        # tests/test_tool.py, including your domain assertion
python -m wati_kit submit --hub http://<hub>:8000
#   same version already submitted? python -m wati_kit submit --hub ... --bump
```

`submit` prints the Hub's own `validation_log` — what comes back from a kit submission is indistinguishable
from a textarea submission, because it reaches the identical `POST /mcp/packages/submit` code path.

## Two ways to the same place

| | Web form (`/mcp-packages`) | Kit zip |
|---|---|---|
| Where the code lives | Browser textarea | Developer's own filesystem/editor |
| Local validation before submit | No — submit and read the result | Yes — `wati_kit validate`, as many times as needed, no network |
| LLM-assisted development | Possible by pasting into a chat | Natural — point an agent at the folder, `CLAUDE.md` is the brief |
| Submission endpoint | `POST /mcp/packages/submit` | `POST /mcp/packages/submit-kit` (zip) or `wati_kit submit` (same payload as the form) |
| What the Hub actually registers | `manifest.json` fields + `server.py` text | identical — only `manifest.json` + `server.py` are read out of the zip |

`submit-kit` never extracts the zip to disk: it reads only the `manifest.json` and `server.py` entries
(at the top level or one folder down, 2 MB cap each) directly from the archive, so nothing else in the
zip — fixtures, the validator, a stray file — reaches the Hub's filesystem. A `contract_version` mismatch
(an old kit) is rejected with a message to download a fresh one.

## Versioning

`KIT_VERSION` (`backend/app/mcp/contract.py`) is independent of `CONTRACT_VERSION`. Bump `KIT_VERSION`
when the template files change in a way developers should pick up (a new helper, a validator fix);
bump `CONTRACT_VERSION` only when the input/output contract itself changes — that's the one
`submit-kit` actually checks, because an old kit built against an old contract could validate
successfully against stale rules and still fail when the Hub re-checks it.

## Deferred

- **Zip signing / provenance.** Nothing proves a submitted zip came from a kit the Hub issued, or that it
  wasn't hand-edited outside `server.py`/`manifest.json` — acceptable today because only those two files
  are ever read, but there is no cryptographic binding between a kit download and its later submission.
- **Multi-file submissions.** The kit can contain whatever a developer wants locally; the *submission* is
  still exactly one `server.py`. A tool needing a helper module or a non-stdlib/pandas dependency can't
  be submitted through this path (same limitation as `PACKAGE_SUBMISSION.md`).
- **Kit update notifications.** A developer holding an old kit has no automatic way to learn
  `KIT_VERSION` moved; `submit-kit`'s `contract_version` check only catches a *contract* change, not a
  template-only one.
- **Running against a real Local Runtime Agent** instead of the mock Hub (`LOCAL_AGENT_DESIGN.md`) —
  `--hub` already accepts any URL, so this is mostly a documentation gap once such an Agent exists.
