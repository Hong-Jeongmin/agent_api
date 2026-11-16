# WATI Tool Kit

WATI Hub에 등록할 Wafer Test 분석 Tool(MCP 서버) 하나를 만드는 개발 키트입니다. **제출물은 `server.py` 한 파일**이고,
나머지는 그 파일을 Hub 검증에 통과하는 상태로 만들기 위한 도구입니다. Claude Code 등 LLM 에이전트와 함께 작업하려면
이 폴더를 열고 `CLAUDE.md`(= `AGENTS.md`)를 읽게 하면 됩니다 — 규약·절차·금지 사항이 거기에 있습니다.

```
python -m venv .venv && .venv/bin/pip install -r requirements.txt   # Windows: .venv\Scripts\pip
python -m wati_kit validate          # Hub와 같은 검증을 로컬에서 (mock Hub + fixtures/ 자동)
#   ... server.py의 TODO를 채운다 ...
python -m wati_kit test              # tests/test_tool.py
python -m wati_kit submit --hub http://127.0.0.1:8000     # 제출 → Hub 검증 로그가 그대로 출력됨
python -m wati_kit submit --hub ... --bump                 # 수정 후 재제출 (patch 버전 +1; 같은 버전은 재제출 불가)
python -m wati_kit serve [PORT]      # mock Hub만 띄우기 (server.py를 직접 실행해 볼 때 WATI_HUB_URL로 지정)
```

| 파일 | 역할 |
|---|---|
| `server.py` | **제출물.** 상단 헬퍼 블록(`wati_*`, `wati_result`)은 수정 금지, `# TODO`만 채움 |
| `manifest.json` | server_id/version/owner/카테고리/tool 선언/smoke test. 관리자 리뷰 화면에 표시됨 |
| `wati_kit/validate.py` | Hub 제출 검증(spawn → tools/list → 입력 규약 → smoke → 출력 규약)과 동일한 코드·로그 형식 |
| `wati_kit/contract.py` | Hub의 `backend/app/mcp/contract.py` 그대로(바이트 동일). 어휘는 `contract_data.json` |
| `wati_kit/mock_hub.py` | `fixtures/`를 Hub의 `/data/lots/...`, `/ontology/...` 경로로 서빙 |
| `fixtures/` | 시뮬레이션 Lot `ABC123`(die 19,225개 × 26열, wafer/bin 요약, test item ontology 15종) |
| `tests/test_tool.py` | 모든 tool을 smoke 인자로 호출해 규약 확인 + 도메인 assert(TODO) |

제출 뒤에는 Hub 관리자가 `/mcp-packages` 화면에서 검증 로그·발견된 스키마를 보고 승인 → 활성화하며, 활성화되는 순간
Claude 분석 루프의 tool 목록에 `mcp_<namespace>_<tool>`로 노출됩니다. 웹 화면에서 이 폴더를 zip으로 압축해 올려도 같은 제출입니다.
