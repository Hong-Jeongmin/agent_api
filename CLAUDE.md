# CLAUDE.md — WATI (Wafer Test AI Orchestrator)

반도체 Wafer Test(EDS/CP) 엔지니어를 돕는 AI Agent 플랫폼. FastAPI + LangGraph(백엔드) / React + Vite + Tailwind(프론트).
사내망이 없는 환경이라 HUB(메타데이터) / LOCAL(STDF 저장소) / REMOTE(Yield DB) 3계층을 `simulation/`의 시드 고정
가짜 데이터로 대체했다.

문서 포인터 — 길어서 필요한 절만 읽을 것:
- `shared_.md` — 공동 개발자 온보딩(흐름도, DB 테이블, 시나리오, 코드 지도). README가 가리키는 `ONBOARDING_공동개발자.md`는 이 파일이다.
- `README.md` — Phase별 구현 기록(agentic 루프, 품질 루프, 위키 규약, API 표).
- `DEVELOPER_GUIDE.md`, `docs/mcp/` — MCP 통합 MVP와 그 제약.

## 명령어

macOS/Linux 기준. Windows는 `.venv/bin/python` → `.\.venv\Scripts\python`.

```bash
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt   # Python 3.11+
.venv/bin/python -m simulation.generator.run_generate_all           # 시뮬레이션 데이터 + 위키 생성 (index/lint 자동)
.venv/bin/python -m backend.scripts.build_rag_index                 # RAG 인덱스
.venv/bin/python -m uvicorn backend.app.main:app --reload --port 8000   # API (화면 없음, /health, /docs)
cd frontend && npm ci && npm run dev                                # http://localhost:5173 (Node 20+)

.venv/bin/python -m pytest backend/tests -q                         # 전체 (오프라인, API 키 불필요)
.venv/bin/python -m pytest backend/tests/test_tools.py::test_yield_db_query_rejects_non_select   # 단일 테스트
cd frontend && npm run build && npm run lint                        # 타입 체크 + 빌드, oxlint

# 위키 문서 추가/수정 후 (lint가 실패하면 색인 중단)
.venv/bin/python -m backend.scripts.wiki_lint && .venv/bin/python -m backend.scripts.wiki_index && .venv/bin/python -m backend.scripts.build_rag_index
```

- `.env`에 `ANTHROPIC_API_KEY`가 없으면 `FakeLLMClient` → 규칙 Planner + 고정 파이프라인(오프라인 모드)으로 전부 동작한다.
- 테스트는 항상 오프라인이다: `backend/tests/conftest.py`가 키를 비우고 테스트마다 tmp hub DB를 쓴다. LLM 경로는 스크립트된
  대체 클라이언트로 검증한다(`test_agentic_analysis.py`, `test_planner.py`).
- 재색인 후 서버 재시작은 필요 없다(인덱스 mtime 확인). 시뮬레이션 스키마를 바꾸면 `run_generate_all`부터 다시.

## 플랫폼 목표 구조 — 5개 영역

| 영역 | 현재 위치 | 상태 |
|---|---|---|
| ① 공통 하네스 | `backend/app/{core,tools,skills,orchestrator,llm,hitl,agents,mcp,api}` | 구현됨 |
| ② 공통 지식저장소 | `simulation/knowledge_wiki/` + `backend/app/{wiki,rag}` + REMOTE `test_item` 테이블(ontology) | 구현됨 |
| ③ 개인 분석 공간 (웹 UI) | Thread 단위 Chat/Workspace 화면만 있음 — 사용자 개념 없음 | **계획됨** |
| ④ Dashboard | `api/routes_dashboard.py`, `routes_metrics.py` + `pages/DashboardPage.tsx` (운영·품질 지표) | **부분** — 엔지니어용 수율/Bin/장비 대시보드는 계획됨 |
| ⑤ Tool 개발 공간 | `@tool` 레지스트리 + `EXAMPLE_MCP_SERVER/` | **부분** — 샌드박스/승격 절차는 계획됨 |

원칙: ③④⑤는 ①②를 **재사용**해서 만든다. 새 영역이 자체 실행 경로·자체 지식 저장소를 따로 만들면 Run 추적, HITL,
운영 지표, 품질 루프가 그 영역에서만 끊긴다.

## ① 공통 하네스

```
backend/app/
├─ orchestrator/  graph.py(LangGraph) · planner.py(rule_plan + LLM PlanDecision) · nodes.py(intent별 노드)
│                 agentic_analysis.py(agentic 루프) · analysis_toolbox.py(LLM이 고르는 action) · service.py(턴 실행)
├─ tools/         @tool → TOOL_REGISTRY. 실제 시스템 연동 시 교체 지점
├─ skills/        순수 계산(yield, bin_pareto, wafermap, parametric, site/tester correlation, trend, chip_inspection, …)
├─ agents/        registry.py — Core / Test Data Analysis / Smart Report agent와 tool 바인딩
├─ llm/           client.py(Anthropic 래퍼 + FakeLLMClient) · citations.py · fallback_synthesis.py
├─ hitl/          policy.py · approval_manager.py
├─ mcp/           registry.json · stdio.py · registry.py
├─ quality/       evaluation.py(회귀평가) · ops_metrics.py · knowledge_ops.py
├─ core/          config.py(Settings/.env) · db.py(hub.sqlite 모델) · tracking.py(Run/Artifact) · versions.py · bootstrap.py
└─ api/           routes_*.py — 화면별 REST/SSE
```

Intent 흐름: Planner → `domain_qa` | `yield_analysis` / `smart_report` / `chip_analysis`(agentic 분석 루프) | `data_gathering` |
`lot_comparison` | `db_action`(HITL) | `clarify`. 모든 tool/skill/LLM 호출은 `runs` 테이블에 1건씩 기록된다.

규칙:
- **Tool**은 `@tool(name, location, approval, description)`(`tools/base.py`)으로 정의하고, `tools/__init__.py`에 모듈 import를
  추가해야 등록된다. `location`은 `HUB|LOCAL|REMOTE`, `approval`은 `always|conditional|auto`.
- Tool 실행은 항상 `execute_tool(ctx, name, **params)`(`tools/executor.py`)로 한다 — Run 기록과 Artifact 등록
  (`ToolResult.extra["artifact_spec"]`)이 여기서 일어난다. `TOOL_REGISTRY[name].fn`을 직접 부르지 말 것.
- **Skill**은 DataFrame을 받아 `SkillResult`(`skills/base.py`)를 돌려주는 순수 함수. DB/파일 접근은 Tool 쪽에 둔다.
  호출은 `execute_skill`(`skills/executor.py`).
- `TOOL_REGISTRY`에 등록만 해서는 agentic 루프가 모른다. LLM이 고르게 하려면 `orchestrator/analysis_toolbox.py`에
  `_strict(...)` 스키마와 `_act_<name>` 메서드를 쌍으로 추가한다.
- 오프라인 경로를 항상 유지한다. LLM 판단을 추가하면 같은 자리의 규칙/고정 경로(`planner.rule_plan`,
  `nodes._fixed_yield_pipeline`)도 갱신하고, LLM 실패 시 같은 턴 안에서 폴백되게 한다.
- 위험 작업(삭제·대용량 조회/다운로드)은 HITL(`hitl/policy.py`, LangGraph `interrupt()`)을 거친다. `yield_db.query`는 SELECT만 허용.
- 프롬프트, tool description, planner 규칙, chunking을 바꾸면 `core/versions.py`의 `PROMPT_VERSION`을 올린다
  (주간 지표가 이 값으로 그룹핑된다).
- numpy/pandas보다 `backend.app.core.bootstrap`을 먼저 import한다(`main.py`, `conftest.py` 첫 줄 참고 — OpenBLAS 메모리 오류 방지).
- 새 API는 `api/routes_<name>.py`에 router를 만들고 `main.py`에 `include_router`. 경로·임계치 같은 설정은 하드코딩하지 말고
  `core/config.py`의 `Settings`에 추가한다.
- hub DB 컬럼 추가는 `core/db.py` 모델만 고치면 된다(기동 시 `ALTER TABLE ... ADD COLUMN` 자동). 컬럼 삭제·타입 변경은 자동 처리되지 않는다.
- `simulation/`은 `backend/` 밖에 둔다. 실제 Fab 시스템으로 교체할 때 `tools/*.py`의 연결부만 바뀌어야 한다.

## ② 공통 지식저장소

- 위키: `simulation/knowledge_wiki/` (Obsidian vault). 엔진: `backend/app/wiki/`, 검색: `backend/app/rag/`.
- 모든 문서는 frontmatter 필수: `title`, `type`(concept|reference|runbook|case|query), `source_status`
  (official|primary|compiled-research|verified-operation), `confidence`(high|medium|low). 어휘는 `wiki/schema.py`가 정의한다.
  `confidence`는 답변 어조를 바꾸므로 전부 `high`로 매기지 말 것 (high=공식 스펙·효과 검증된 사례, medium=재발방지 미검증, low=미검증 클리핑).
- 디렉토리 소유권:

  | 디렉토리 | 주인 | 손편집 |
  |---|---|---|
  | `bin_definitions/` `test_program_specs/` `test_item_ontology/` `equipment_manuals/` `system_errors/` `issue_reports/` `glossary.md` | 생성기 | ❌ `simulation/generator/knowledge_docs_generator.py`(+`catalog.py`)를 고친다 |
  | `golden/` | `rag/golden.py` (👎 교정 승인 시) | ❌ |
  | `index.md` | `scripts/wiki_index` | ❌ |
  | `raw/` `concepts/` `runbooks/` `cases/` | 사람 | ✅ |

- `raw/`는 검색에서 제외된다(클리핑 원문이 검증된 8D 리포트를 제치고 1위로 올라온 실측 때문). 해석은 `concepts/`·`runbooks/`에 정리본으로.
- 위키링크는 vault 기준 절대경로 `[[system_errors/E-2003_Site_Contact_Check_Failure]]`.
- 하이브리드 검색 = BM25 × 0.6 + TF-IDF 코사인 × 0.4(`Settings.rag_keyword_weight`). `KnowledgeHit.distance`는 일부러
  **원본 코사인**(`1 - cosine`)을 유지한다 — 지식 갭 탐지(`rag_low_similarity`)가 이 절대 척도를 쓰므로 정규화 점수로 바꾸지 말 것.
- Test Item Ontology의 단일 원천은 `simulation/generator/catalog.py`. REMOTE `test_item` 테이블과 `test_item_ontology/*.md`가 둘 다 여기서 생성된다.
- 정답 시나리오: 이상 Lot `ABC123` — site 3/4 + wafer edge에 Bin 7 집중, `VTH_P1` 이탈 → probe card 니들 마모. 수율 ≈77.7% vs 정상 ≈95%.
  테스트가 이 시나리오에 의존하므로 생성기 시드·분포를 바꾸면 테스트도 같이 확인한다.

## ③ 개인 분석 공간 — 웹 UI (계획됨)

엔지니어가 웹 UI에서 자기 데이터를 올리고, 분석하고, 결과를 모아 두는 공간. 구현 시 따를 규약:

- 선행 조건: 현재 사용자/인증 개념이 없다. 먼저 `user_id`를 도입하고 `threads`·`artifacts` 등에 owner 컬럼을 추가한다
  (`core/db.py`). 인증 방식은 아직 미정이므로 임의로 정하지 말고 확인할 것.
- 저장 위치: 파일은 `simulation/local_storage/workspaces/<user_id>/`(LOCAL 계층, `.gitignore` 대상), 메타데이터는 hub DB.
  경로는 `Settings`에 추가한다.
- 분석 실행은 새로 만들지 않는다. SSE 채팅(`routes_chat_stream.py`), `POST /data/analyze`, `execute_tool`/`execute_skill`을
  재사용해야 Run·Artifact·운영 지표·HITL이 자동으로 따라온다.
- 개인 데이터는 공통 지식저장소로 자동 승격하지 않는다. 승격은 golden 검수 흐름처럼 사람이 승인하는 명시적 경로로만.
- 프론트: `pages/WorkspacePage.tsx`를 확장하거나 새 페이지를 만들고 `App.tsx` 라우트 + `components/layout/Sidebar.tsx`에 추가.
  API 호출은 `api/client.ts`·`api/hooks.ts`(react-query)·`api/types.ts` 패턴을 따른다.

## ④ Dashboard

- 현재: 운영 알림 배너, KPI, 주간 만족도/회귀평가 정확도 추세(`GET /dashboard/summary`, `/metrics/weekly`, `/metrics/ops`, `/metrics/alerts`).
- 계획: 엔지니어용 수율/Bin Pareto/장비·site 추이 대시보드, 그리고 개인 공간(③)의 사용자별 대시보드.
- 데이터는 기존 Tool/Skill 결과를 재사용한다 — 라우트에 SQL을 직접 쓰지 말 것. UI는 `components/dashboard/`(`StatTile`,
  `LocationRatioBar`, `WeeklyQualityTable`, `OpsSection`)를 재사용한다.
- 만족도처럼 표본이 희소한 지표는 n을 같이 표시한다(기존 주간 표의 규칙).

## ⑤ Tool 개발 공간

내부 Tool 추가 체크리스트:
1. `backend/app/tools/<domain>_tools.py`에 `@tool` 함수 — `ctx: ToolContext`를 첫 인자로, `ToolResult` 반환.
2. `backend/app/tools/__init__.py`에 import 추가.
3. (LLM이 고르게 하려면) `orchestrator/analysis_toolbox.py`에 `_strict` 스키마 + `_act_<name>`.
4. `agents/registry.py`의 해당 agent `tool_names`에 바인딩.
5. (Tool 실행 타일이 필요하면) `frontend/src/lib/tools.ts` + `ToolComposer`. 실행은 항상 채팅 턴을 거친다 — Tool 페이지에서 REST로 직접 실행하는 경로는 만들지 않는다.
6. `backend/tests/`에 오프라인 테스트(`session`, `thread` fixture 사용).
7. description을 바꿨다면 `PROMPT_VERSION` 올리기.

MCP 서버:
- `EXAMPLE_MCP_SERVER/server.py` 패턴(`mcp==2.3.0`, stdio, `@mcp.tool()`). 지금 agent가 보는 MCP tool은 읽기 전용이어야 하고
  명령 문자열·임의 경로·환경변수 오버라이드를 인자로 받지 않는다.
- 등록은 `backend/app/mcp/registry.json` 메타데이터 + `backend/app/mcp/stdio.py`의 `_ENTRYPOINTS` 고정 매핑. JSON에 실행 명령을
  넣지 않는다. 확인: `GET /mcp/servers`, `GET /mcp/tools`.
- 위 고정 매핑을 손으로 안 고치고 개발자가 자가 제출할 수 있는 경로: `POST /mcp/packages/submit`(단일 파일, `read_only`만) →
  관리자가 `GET /mcp/packages/{id}`로 검증 로그·발견된 스키마를 보고 `approve`/`enable`(또는 `reject`) → `enable` 하나로
  `discover_tools()`/`registry_snapshot()`(= agentic 루프가 보는 도구 목록)에 코드 수정 없이 반영된다. 파일마다 SHA-256을
  고정하고 실행 시점마다 재검증한다. 같은 `server_id`는 하나의 version만 `enabled`일 수 있어, 새 버전 enable이 곧 이전
  버전의 자동 승격 해제(=코드 재배포 없는 rollback)다. `disable`은 즉시 kill switch. 자세한 내용/제약은
  `docs/mcp/PACKAGE_SUBMISSION.md`, 구현은 `backend/app/mcp/packages.py` + `routes_mcp.py`.
- 제출 패키지는 **Tool Contract**(`docs/mcp/TOOL_CONTRACT.md`, 단일 원천 `backend/app/mcp/contract.py`)를 따른다: 입력 이름은
  `analysis_toolbox.py`와 같은 표준 어휘(`lot_id`, `wafer_id`=`ABC123_W01`, `test_name`, `bin_no`, `chip_id`…), 그 외는 스칼라만;
  반환은 `wati_result(summary, data, table≤5)`; 데이터는 `wati_die/wafers/bins/ontology` 헬퍼(Hub `GET /data/lots/{lot}/…`)로만.
  폼(`/mcp-packages`)이 선언→스캐폴드를 생성하고 검증기가 `contract_violation`으로 잡는다. 표준 어휘를 바꾸면 contract.py와
  `analysis_toolbox.py`의 action 파라미터 이름이 같이 움직여야 한다.
- 폼에서 바로 하는 대신 **개발 키트(.zip)**를 받아 로컬/LLM으로 개발할 수도 있다(`docs/mcp/TOOL_KIT.md`): `POST /mcp/packages/kit`가
  CLAUDE.md·검증기(`wati_kit/validate.py`, Hub와 같은 `contract.py`를 바이트 그대로 포함)·mock Hub·시뮬레이션 Lot fixture·테스트가
  든 zip을 내려주고, `POST /mcp/packages/submit-kit`(또는 `python -m wati_kit submit`)이 그 결과를 제출한다. zip에서도
  `manifest.json`+`server.py` 두 파일만 읽으므로 제출물 자체는 폼과 동일하다. 키트 템플릿은 `backend/app/mcp/kit_template/`,
  빌드/파싱은 `backend/app/mcp/kit.py`.

계획: 개발자가 하네스 위에서 Tool을 만들고 로컬 테스트하는 샌드박스 디렉토리(템플릿 + 테스트 하네스)를 두고, 리뷰·승인된 것만
`backend/app/tools/` 또는 MCP 레지스트리로 승격한다. 운영용 로컬 MCP의 요구사항(서명·allowlist·타임아웃 등)은 `docs/mcp/MCP_ARCHITECTURE.md` 참고.

엔지니어 PC(Local Runtime Agent)에서 Tool을 실행하는 통신 방식(long-polling job lease)과 그 API 스켈레톤
(`routes_runtime.py`의 `/runtime/agents/*`, `backend/app/runtime_agents/manager.py`, `core/db.py`의 `RuntimeAgent`/`RuntimeJob`)은
`docs/mcp/LOCAL_AGENT_DESIGN.md` 참고 — 아직 실제 Windows Agent 실행파일이나 agentic 루프 연결은 없다(테스트/수동 호출만 가능).
이 "Runtime Agent"는 `agents/registry.py`의 `AgentDef`(Core/Test Data Analysis/Smart Report Agent)와 다른 개념이다.

## 주의

- `.env`에 실제 API 키가 들어 있다. 출력·공유·커밋하지 말 것(`.gitignore` 대상). 새 설정은 `.env.example`에 주석과 함께 추가.
- 재생성물(커밋·편집 대상 아님): `.venv/`, `frontend/node_modules/`, `frontend/dist/`, `backend/hub_db/*.sqlite*`,
  `simulation/local_storage/artifacts/`, `simulation/rag_index/`. 아티팩트는 lot/wafer/test 단위 고정 파일명이라 같은 대상은 덮어쓴다.
- CORS는 개발용으로 localhost 임의 포트를 허용한다(`main.py`). 운영 배포 시 좁혀야 한다.
- 미구현(배포 전): 인증/권한, rate limit, readiness 헬스체크, 백업·아티팩트 TTL, Postgres + 작업 큐 전환.
- 루트의 `scratch_final_check.py`는 서버를 띄운 상태에서 쓰는 임시 스모크 스크립트다.
- 문서와 UI 문구는 한국어, 코드 식별자와 docstring은 영어 혼용 — 주변 코드의 언어를 따른다.
