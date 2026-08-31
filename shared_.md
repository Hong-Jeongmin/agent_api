# WATI (WT AI Orchestrator) — 공동 개발자 온보딩

> 2026-08-28 기준. 이 문서 하나로 ① 무엇이 어떻게 돌아가는지, ② 데이터가 어디에 무엇으로 저장되는지, ③ 내 PC에서 띄우고
> 시뮬레이션하는 방법을 파악할 수 있게 썼습니다. 세부 설계 배경은 [README.md](README.md), 설계서는
> `../wafer_test_ai_orchestrator_설계서_v0.1.md`, 매일의 제작 기록은 `../04. 제작 과정.../개발일지/`에 있습니다.

---

## 0. 폴더를 받았다면 먼저 확인할 것

| 항목 | 내용 |
|---|---|
| **`.env`는 공유 대상이 아님** | Anthropic API 키가 들어 있습니다. 폴더 공유 시 반드시 제외하고, 받는 쪽은 `.env.example`을 복사해 자기 키를 넣습니다. 키가 없어도 **오프라인 모드**(규칙 기반 Planner + 고정 파이프라인)로 전부 동작합니다. |
| 재생성 가능한 것(공유 불필요) | `.venv/`, `frontend/node_modules/`, `frontend/dist/`, `__pycache__/`, `.pytest_cache/` |
| 상태 파일(공유해도 되고 지워도 됨) | `backend/hub_db/*.sqlite*`(대화·Run·피드백 이력), `simulation/local_storage/artifacts/`(생성된 이미지·CSV·리포트). 지우면 빈 상태로 시작하고 서버 기동 시 자동 생성됩니다. |
| 시뮬레이션 데이터 | `simulation/remote_db/yield_db.sqlite`, `simulation/local_storage/stdf_raw/*.parquet`, `simulation/rag_index/`는 아래 명령으로 **재현 가능**(시드 고정). |

---

## 1. 한 장 요약 — 무엇인가

반도체 Wafer Test(EDS/CP) 도메인의 **AI 오케스트레이터 에이전트**. 사용자가 채팅으로 요청하면 Claude가 의도를 판정하고,
분석이 필요하면 **데이터를 보며 분석 tool을 스스로 골라 실행하는 agentic 루프**를 돌린 뒤, 근거·가설·조치를 담은 답변과
산출물(테이블·wafer map·리포트)을 돌려줍니다. 사내망이 없어 REMOTE(Yield DB)/LOCAL(STDF)/HUB(메타데이터) 3계층을
**시뮬레이션 데이터**로 대체했고, 실제 시스템으로 바꿀 때는 `backend/app/tools/*.py`의 연결부만 교체하면 됩니다.

```
사용자 ──(Chat / Tool 실행 타일)──▶ FastAPI ──▶ LangGraph 그래프
                                               │
        ┌──────────────────────────────────────┴───────────────────────────────┐
        │ Planner (Core Agent)  키 있음: Claude structured output              │
        │                       키 없음: 키워드/정규식 규칙                    │
        └── intent ──┬─ domain_qa ─────── golden.lookup → knowledge.search → LLM 종합
                     ├─ yield_analysis ─┐
                     ├─ smart_report ───┤  Agentic 분석 루프 (Core가 tool 선택, Test Data Analysis Agent가 실행)
                     ├─ chip_analysis ──┘  → finish_analysis → (smart_report/chip: Smart Report Agent가 리포트 export)
                     ├─ data_gathering ── stdf.parse → data.export_table (CSV)
                     ├─ lot_comparison ── yield_db.query ×4 → lot-comparison skill
                     ├─ db_action ─────── HITL interrupt() → 승인 후 db.delete
                     └─ clarify ───────── 되묻기 (LOT/chip 불명확)
        모든 단계는 Run(+Artifact)으로 기록 → Chat Run 카드 / Run 탭 / Workspace / 운영 지표의 원천
```

---

## 2. 전체 흐름도

### 2-1. 한 턴의 실행 흐름 (Chat 메시지 1건)

```mermaid
sequenceDiagram
    participant U as 사용자(브라우저)
    participant FE as React(5173)
    participant API as FastAPI(8000)
    participant G as LangGraph
    participant LLM as Claude
    participant T as Tools/Skills
    participant DB as hub.sqlite

    U->>FE: 메시지 입력 or Tool 타일→ToolComposer 실행
    FE->>API: POST /threads/{id}/messages/stream (SSE)
    API->>G: start_turn (백그라운드 스레드)
    G->>LLM: Planner: intent/LOT/chip/날짜 추출 (규칙 힌트 + 최근 6턴 맥락)
    loop Agentic 분석 (yield/report/chip)
        G->>LLM: Analysis Planner · step N (현황 + 지금까지 tool 결과)
        LLM-->>G: 다음 tool 선택 (여러 개 병렬 가능) / finish_analysis
        G->>T: 선택된 tool/skill 실행
        T->>DB: Run + Artifact 기록
        API-->>FE: SSE event:run (Run 카드가 실시간으로 뜸)
    end
    G->>DB: Message(assistant, turn_id, intent, model, prompt_version) 저장
    API-->>FE: SSE event:final {answer, artifacts[]}
    FE->>U: 답변 + 인라인 산출물 카드(테이블/이미지/다운로드)
```

### 2-2. 품질 루프 (배포 후 운영)

```mermaid
flowchart LR
    A[답변] -->|👍/👎 + 사유| B[message_feedback]
    B -->|👎이면 자동| C[golden_dataset_entries<br/>status=draft<br/>+ 봇이 본 검색결과 첨부]
    C -->|전문가 교정·원인유형·승인| D[approved]
    D -->|apply| E[knowledge_wiki/golden/*.md<br/>RAG 재빌드]
    E -->|유사 질문| F[golden.lookup → 검증 답변 직접 서빙]
    D -->|주간| G[회귀 평가 eval_runs<br/>LLM 채점: 사실일치/인용/검색 hit]
    B --> H[/metrics/weekly 만족도 추세]
    G --> H
    A --> I[/metrics/ops 지연·오류·폴백·토큰·비용]
    I --> J[/metrics/alerts → webhook]
```

### 2-3. 3개 Agent의 역할 (실행 경계 기준)

| Agent | 역할 | 언제 |
|---|---|---|
| **Core Agent (Domain Knowledge Chatbot)** | 요청 해석·라우팅(Planner), 분석 루프에서 "다음 tool" 결정, 지식 검색·ontology·과거 사례 조회, 종합 답변 | 모든 턴 + `domain_qa` |
| **Test Data Analysis Agent** | 데이터 수집·분석 tool/skill 실행(STDF 파싱, Yield DB 조회, wafer map, Cpk, site/tester 상관, 추이, chip 검사, Lot 비교, CSV export) | 분석 계열 intent |
| **Smart Report Agent** | 결론을 리포트 섹션으로 구성 + HTML export | `smart_report`, `chip_analysis`의 마지막 |

판단(LLM 호출)은 모두 Core가 하고, 두 sub-agent는 "어느 agent가 그 tool을 실행했는지"를 Run에 태그하는 실행 경계입니다.
Agent 화면(개발자 그룹 → Agent)에서 agent별 tool 바인딩·실행 위치(LOCAL/HUB/REMOTE)·승인 정책을 볼 수 있습니다.

---

## 3. 데이터베이스 / 데이터 저장소 — 무엇이 어디에 있나

### 3-1. HUB 메타데이터 — `backend/hub_db/hub.sqlite` (SQLAlchemy, 서버 기동 시 자동 생성·컬럼 자동 추가)

| 테이블 | 내용 | 주요 컬럼 |
|---|---|---|
| `threads` | 채팅 세션 | `kind`(chat / **eval**=회귀평가 트래픽, 지표에서 제외) |
| `messages` | 대화 메시지 | `turn_id`(답변↔Run 연결), `intent`, `model`, `prompt_version` |
| `runs` | **모든 tool/skill/LLM 실행 1건씩** | `kind`(llm/tool/skill), `name`, `agent`, `location`, `status`, `duration_ms`, `input/output/cache 토큰` |
| `artifacts` | 산출물 목록 | `kind`(Table/Image/File/JSON), `preview_json`(상위 행), `path`(파일) — 원시 조회 테이블은 등록 안 함 |
| `hitl_approvals` | 승인 대기/처리 (db.delete 등 High risk) | `status` |
| `message_feedback` | 👍/👎 | `reason`(incorrect/no_source/incomplete/irrelevant/slow/other), `comment` |
| `golden_dataset_entries` | 👎 검수 큐 → 전문가 교정 Q&A | `status`(draft/approved/applied), `root_cause`, `retrieved_sources_json`, `expected_sources` |
| `analysis_cases` | 완료된 분석의 원인 요약(다음 유사불량 분석 때 `case_history.search`로 재활용) | `lot_id`, `top_bin_no`, `signature_test_name`, `pattern`, `root_cause_summary` |
| `eval_runs` / `eval_results` | 골든셋 회귀 평가 결과 | `accuracy_pct`, `retrieval_hit_rate_pct`, 항목별 `factual_score`(0~2)·`hallucinations` |
| `agent_configs` | (예약) | |

같은 폴더의 `checkpoints.sqlite` = LangGraph 체크포인트(HITL 대기 상태가 서버 재시작 후에도 살아남음).

### 3-2. REMOTE Yield/EDS DB 시뮬레이션 — `simulation/remote_db/yield_db.sqlite`

| 테이블 | 내용 |
|---|---|
| `lot` | 6개 Lot: `ABC123`(이상 Lot) + `LOT-9F21, LOT-9F22, LOT-8C03, LOT-8C04, LOT-7A55`(정상). product/process/tester_id/test_program/start_time |
| `wafer` | Lot당 25 wafer 요약: total/pass/fail die, yield_pct, tester_id(wafer 단위 라운드로빈) |
| `bin_summary` | wafer×bin 집계 (die_count) |
| `test_item` | Test Item Ontology 15종: 대분류/중분류, definition, mechanism, limit, 연관 Bin |
| `bin_def` | Bin 1~9 정의 |

접근은 `yield_db.query`(읽기 전용 SELECT만 허용, 100만 행 초과 시 조건부 승인) 등 tool을 통해서만.

### 3-3. LOCAL STDF 저장소 — `simulation/local_storage/`

| 경로 | 내용 |
|---|---|
| `stdf_raw/{lot_id}.parquet` | die-level 데이터 6개 Lot × 19,225 die × 26열: `chip_id`({lot}_W{wafer 2자리}_D{x}_{y}), die_x/die_y, site(1~4), tester_id, hard/soft_bin, bin_name, test item 15개 측정값 |
| `artifacts/wafermaps/`, `scatter_plots/`, `chip_scatter/`, `reports/`, `raw_exports/` | tool이 만든 PNG/HTML/CSV (파일명이 lot/wafer/test 단위로 고정 → 같은 대상은 덮어씀) |

**이상 Lot `ABC123`의 시나리오**: site 3/4 + wafer edge 영역에 Bin 7(Param High Edge, Vth High / Edge-Ring) 집중, signature test
`VTH_P1` 규격 이탈 → "probe card 니들 마모"가 정답. 수율 ≈77.7% vs 정상 ≈95%.

### 3-4. 도메인 지식 — `simulation/knowledge_wiki/` (Markdown 35개) → `simulation/rag_index/tfidf_store.pkl`

| 폴더 | 문서 |
|---|---|
| `bin_definitions/` | Bin 정의서 v3 |
| `test_item_ontology/` | 15개 test item 온톨로지 |
| `equipment_manuals/` | TESTER-01~04 매뉴얼 (probe card 교체 100,000 touchdown / CONT_RES +30% 등) |
| `system_errors/` | 전산 에러 7종 (E-1001 GPIB, E-2003 Site Contact, …) |
| `issue_reports/` | 8D 리포트 3건 (LOT-7Q88/6R14 probe card 마모, LOT-5K02 Bin6) |
| `test_program_specs/` | TP 리비전별 limit 3종 |
| `glossary.md` | 용어집 |
| `golden/` | 전문가 검증 Q&A (품질 관리 → 적용 시 자동 생성) |

검색은 TF-IDF(char n-gram, 외부 임베딩 서버 불필요). 짧은 문서(≤1,500자)는 통째로, 긴 문서는 섹션+제목으로 chunk.

---

## 4. 실행 방법 (Windows / PowerShell 기준)

사전 요구: **Python 3.11+** (개발은 3.14), **Node 20+** (개발은 24). 포트 8000(백엔드), 5173(프론트) 사용.

```powershell
cd <공유받은 경로>\wafer-ai-orchestrator

# 1) 파이썬 환경
python -m venv .venv
.\.venv\Scripts\pip install -r requirements.txt

# 2) 시뮬레이션 데이터 + RAG 인덱스 (시드 고정 → 누가 돌려도 같은 데이터)
.\.venv\Scripts\python -m simulation.generator.run_generate_all
.\.venv\Scripts\python -m backend.scripts.build_rag_index

# 3) (선택) Claude 연동 — 없으면 오프라인 모드로 동작
copy .env.example .env      # ANTHROPIC_API_KEY=... 입력 (모델 기본 claude-opus-5)

# 4) 백엔드
$env:OPENBLAS_NUM_THREADS="1"      # 메모리 적은 PC의 numpy 오류 예방
.\.venv\Scripts\python -m uvicorn backend.app.main:app --port 8000 --reload

# 5) 프론트 (새 터미널)
cd frontend
npm install
npm run dev -- --strictPort --port 5173   # CORS가 5173/3000만 허용하므로 포트 고정
```

브라우저: **http://localhost:5173** (IPv6 `localhost`로 열림 — `127.0.0.1`로는 안 열릴 수 있음). API 문서: http://localhost:8000/docs

### 4-1. 테스트

```powershell
.\.venv\Scripts\python -m pytest backend/tests -q      # 84개, ~50초, API 키 없이(오프라인) 실행됨
cd frontend; npm run build                              # 타입 체크 + 빌드
```

테스트는 API 키를 무시하고 `FakeLLMClient`(오프라인)로 돌아 크레딧을 쓰지 않습니다. agentic 루프/Planner의 LLM 경로는
스크립트된 대체 클라이언트(`tests/test_agentic_analysis.py`, `test_planner.py`)로 검증합니다.

---

## 5. 시뮬레이션 시나리오 — 이렇게 해보세요

### 화면 지도
| 메뉴 | 용도 |
|---|---|
| **Chat** | 자연어 요청. 우측 가장자리 손잡이에 마우스를 올리면 Context/Artifacts/Run 패널(📌으로 고정) |
| **Tool 실행** | 타일 선택 → Chat으로 이동 → 구조화 입력(LOT/날짜/wafer·die 좌표/CSV) → 같은 채팅 경로로 실행 |
| **Workspace** | 세션별 산출물 목록/다운로드 |
| **HITL 승인** | 승인 대기 큐 |
| **Dashboard** | 운영 알림·지표(7일), KPI, 주간 만족도/정확도 추세 |
| **품질 관리** | 👎 검수 큐 → 교정 → 승인 → 적용 / 회귀 평가 / 지식 공백 / 문서 현황 |
| **개발자 ▸ Agent** | agent별 tool 바인딩 (사이드바 맨 아래 접힘) |

### 추천 순서
1. **지식 챗봇**: `E-2003 에러 원인이 뭐고 어떻게 조치해?` / `probe card는 언제 교체해야 하고 마모 지표가 뭐야?` → 답변 아래 참고 문서, 우측 Context 칩 확인.
2. **수율 분석(agentic)**: `LOT ABC123 7월 수율 왜 떨어졌어?` → Run 카드에서 `Analysis Planner · step N`이 tool을 고르는 이유를 읽어보세요(키 있을 때, 약 50~75초).
3. **Fail Chip Analysis**: Tool 실행 → LOT `ABC123`, wafer `1`, die `-15`, `-4` → chip 판정 첫 줄 + chip outlier 산점도(빨간 별) + 리포트.
4. **HITL**: `temp_analysis 임시 데이터 삭제해줘` → 승인 카드에서 승인/거부.
5. **품질 루프**: 아무 답변에 👎(사유 선택) → 품질 관리 검수 대기에서 교정 → 승인 → 적용 → 같은 질문 다시 → "전문가 검증 답변" 배지.
6. **회귀 평가**: 품질 관리 → 회귀 평가 → 지금 실행(골든 항목당 30초·API 비용 발생).

### 알아두면 좋은 동작
- 키가 없으면 Planner는 키워드 규칙(`LOT ...`, `수율/분석/리포트/수집/비교`, chip_id 패턴)만 인식합니다. 문장을 자유롭게 바꿔 보려면 키가 필요합니다.
- LLM 호출이 실패하면 같은 턴에서 오프라인 경로로 폴백되며 Run에 `Agentic analysis fallback`이 남습니다.
- 백엔드 코드를 바꾸면 `--reload`가 재시작해 줍니다. 시뮬레이션 데이터 스키마를 바꾸면 2)번을 다시 실행하세요.

---

## 6. 코드 지도 — 어디를 보면 되나

```
backend/app/
├─ orchestrator/   graph.py(그래프) · nodes.py(intent별 노드) · planner.py(규칙+LLM Planner)
│                  agentic_analysis.py(agentic 루프) · analysis_toolbox.py(LLM이 고르는 12+ action) · service.py(턴 실행/메시지 저장)
├─ tools/          설계서 6장 Tool들 (@tool 데코레이터 → TOOL_REGISTRY). 실제 시스템 연동 시 이 파일들만 교체
├─ skills/         계산 로직(yield/bin_pareto/wafermap/parametric/site·tester correlation/trend/chip_inspection/lot_comparison/smart_report)
├─ agents/         registry.py — 3 agent와 tool 바인딩
├─ llm/            client.py(Anthropic SDK 래퍼 + FakeLLMClient) · answer_format.py · fallback_synthesis.py
├─ rag/            vector_store.py(TF-IDF) · ingest.py(chunking) · golden.py(검증 답변 적용/조회)
├─ quality/        evaluation.py(회귀 평가) · ops_metrics.py(운영 지표/알림) · knowledge_ops.py(지식 공백/문서 현황)
├─ hitl/           승인 정책·큐
├─ core/           config.py(.env 설정) · db.py(테이블) · tracking.py(Run/Artifact 기록) · versions.py(PROMPT_VERSION)
└─ api/            routes_*.py — 화면별 REST/SSE
backend/scripts/   build_rag_index.py · run_weekly_eval.py · check_alerts.py
simulation/        generator/(데이터·위키 생성) · remote_db/ · local_storage/ · knowledge_wiki/ · rag_index/
frontend/src/      pages/(화면) · components/chat/(Run 카드·ToolComposer·ArtifactPreviewCard·RightPanel) · api/(hooks/types)
```

프롬프트·tool 설명·chunking을 바꾸면 `backend/app/core/versions.py`의 `PROMPT_VERSION`을 올려 주세요 — 주간 지표가 이 값으로
답변/평가를 구분해 "무엇을 바꿔서 품질이 변했는지"를 추적합니다.

---

## 7. 아직 안 된 것 (배포 전 확인 예정)
관리자 토큰/권한(품질 관리·Agent 화면 보호), readiness 헬스체크, rate limit, DB 백업·아티팩트 TTL(현재 같은 대상은 파일 덮어씀),
Postgres+작업 큐 전환, 배포 전 회귀평가 게이트 절차, golden hold-out/채점자 보정. 자세한 배경은 README "운영·유지보수 기반" 참고.
