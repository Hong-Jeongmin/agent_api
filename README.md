# WATI (WT AI Orchestrator) — Wafer Test AI Orchestrator

> 처음 오신 공동 개발자는 **[ONBOARDING_공동개발자.md](ONBOARDING_공동개발자.md)** 부터 읽어주세요 — 전체 흐름도, DB 구성,
> 실행 방법, 시뮬레이션 시나리오를 한 장에 정리해 두었습니다. 아래는 단계별 구현 기록입니다.

`wafer_test_ai_orchestrator_설계서_v0.1.md` 설계를 기반으로 한 실행 가능한 백엔드 구현체입니다.
사내망/실제 Fab 데이터에 접근할 수 없는 대회 제출 환경이므로, 설계서의 **HUB(Cloud) / LOCAL(Runtime) / REMOTE(외부 시스템)**
구조를 그대로 살린 시뮬레이션 데이터 계층 위에 멀티 에이전트 오케스트레이터를 구현했습니다.

## Orchestrator 동작 방식 (Phase 6 — workflow에서 agent로)

`ANTHROPIC_API_KEY`가 설정되면 두 지점에서 Claude(`claude-opus-5`, `.env`의 `ANTHROPIC_MODEL`로 변경 가능)가
**결정을 내립니다**. 키가 없으면 동일 자리에서 규칙/고정 파이프라인이 대신 돌아가므로 테스트·오프라인 데모는 그대로 동작합니다.

| 단계 | 키 없음 (offline) | 키 있음 (agentic) |
|---|---|---|
| Planner | 키워드/정규식 규칙(`planner.rule_plan`) | 규칙 결과를 힌트로 받아 Claude가 structured output(`PlanDecision`)으로 intent·LOT·chip·날짜를 추출. 최근 대화 6턴을 함께 보므로 "그 랏 리포트로 만들어줘" 같은 후속 요청이 해석되고, 필요한 LOT이 없으면 `clarify` intent로 **되묻습니다** |
| Test Data Analysis | 고정 12단계 파이프라인(`nodes._fixed_yield_pipeline`) | **Agentic loop**(`orchestrator/agentic_analysis.py`): 수율/Bin Pareto 기본 현황만 결정론적으로 계산해 넘기면, Claude가 `analysis_toolbox.py`의 12개 분석 action(공간 통계·wafer map·site/tester 상관·Cpk·산점도·추이·지식검색·ontology·유사사례·Lot 비교) 중 **데이터가 가리키는 것만 골라** 실행하고, 결과를 보고 다음 action을 정하며, 근거가 충분하면 `finish_analysis`(결론·원인 가설·근거·조치·신뢰도)로 종료합니다. step 예산(`AGENT_MAX_STEPS`, 기본 8) 안에서 동작하고, 매 planning step이 `Analysis Planner · step N` Run으로 기록되어 Chat의 Run 카드에 "왜 이 tool을 골랐는지"가 그대로 보입니다 |
| 종합 답변 | 결정론적 요약(`build_fallback_answer`) | agentic 결론을 그대로 포맷(추가 LLM 호출 없음) |

LLM 호출이 실패하면(네트워크/한도) 같은 턴 안에서 offline 경로로 자동 폴백되며, 폴백 사실이 Run으로 남습니다.
LangGraph 체크포인트는 `backend/hub_db/checkpoints.sqlite`(SqliteSaver)에 영속화되어 서버 재시작 후에도
대기 중인 HITL 승인을 재개할 수 있습니다.

## 답변 품질 관리 루프 (Phase 7 — 피드백 → 검수 → 지식 DB 반영 → 주간 추세)

배포 후 챗봇 품질을 **측정하고 개선하는** 기반. 세 층으로 구성된다.

1. **답변 근거 로그(provenance)** — 모든 `Message`에 `turn_id`/`intent`가 붙어, 그 답변이 어떤 chunk를 검색했고(출처·발췌),
   어떤 tool을 돌렸고, 토큰/지연이 얼마였는지 `GET /messages/{id}/provenance`로 조인된다. 👎 로그 분석의 기반.
2. **👎 사유 + 검수 큐** — 👎 클릭 시 사유(사실 오류 / 출처 없음 / 불완전 / 무관 / 느림 / 기타)를 받고, 그 답변의
   provenance(봇이 본 검색 결과)를 첨부한 golden-dataset **draft를 자동 생성**한다(답변당 1건). `품질 관리` 화면에서
   전문가가 **원인 유형**(지식 없음 / 검색 실패 / 생성 오류 / 질문 모호)을 고르고 봇 답변을 **편집**해 교정 →
   `approve` → `apply`. apply는 교정 Q&A를 `knowledge_wiki/golden/*.md`로 문서화하고 RAG 인덱스를 즉시 재빌드한다
   (지식 없음·검색 실패 케이스 해결). 이후 `domain_qa`는 답변 전에 `golden.lookup`으로 승인된 질문과의 유사도를 확인해,
   같은 질문이면 재생성 없이 **"도메인 전문가 검증 답변"**을 그대로 서빙한다(생성 오류 케이스 해결).
3. **주간 지표** — `GET /metrics/weekly`: ISO 주별 만족도(👍/(👍+👎)), 평가 응답률(평가된 답변/전체 답변), intent별 분해,
   👎 사유 분포, **4주 이동 만족도**. Dashboard의 "주간 답변 만족도 추세" 표에 n과 전주 대비 증감을 함께 표시한다
   (👍/👎는 희소해서 n 없는 만족도는 오해를 낳는다).

4. **주간 회귀 평가 (정확도)** — `backend/app/quality/evaluation.py`. 승인/적용된 golden Q&A 전체에 대해 (a) 검증 답변
   캐시를 **우회**(`eval_mode`)해 봇에게 다시 질문하고, (b) 전문가가 지정한 `expected_sources`가 실제로 검색됐는지
   (retrieval hit), (c) Claude 채점자(structured output `JudgeVerdict`)가 전문가 답변 대비 **사실 일치도 0~2 / 인용 정확성 /
   누락 사실 / 근거 없는 주장**을 매긴다(키 없으면 TF-IDF 휴리스틱 채점자로 표기). 결과는 `eval_runs`/`eval_results`에
   저장되고 `/metrics/weekly`의 주별 `eval`로 합쳐져 Dashboard 표에 "정확도(회귀평가)·검색 hit" 열로 뜬다.
   평가 트래픽은 `kind=eval` 스레드에 격리되어 사용자 만족도 지표에서 제외된다. 실행: 품질 관리 → 회귀 평가 → "지금 실행",
   또는 스케줄러에 `python -m backend.scripts.run_weekly_eval` 등록(예: 매주 월 07:00). API: `POST /evaluation/run`,
   `GET /evaluation/runs[/{id}]`.

   이 지표가 사용자 👍/👎와 다른 점: 트래픽·클릭률에 좌우되지 않고, 위키/프롬프트/검색기를 바꿨을 때 **퇴보를 잡아낸다**.
   "검색 hit는 높은데 정확도가 낮다"면 생성 문제, "hit가 낮다"면 검색/지식 문제로 원인이 분리된다.

## Fail Chip Analysis — chip 자체를 분석 (Phase 8)

agent 검증 중 Planner가 스스로 *"chip 단위 조회 tool이 없어 wafer 분석으로 대체"*라고 적는 것을 발견해 보완했다.
`skills/chip_inspection.py`(신규 Skill `chip-inspection`)가 대상 die의 **15개 측정값 vs spec(out-of-spec/marginal), lot·site 분포
대비 z-score, Bin, edge 반경, 인접 die(5×5) 불량률, 같은 wafer/site 불량률**을 계산한다. chip 요청이면 agentic 루프의 seed에
`target_chip`으로 포함되어 첫 step부터 그 die를 근거로 추론하고(`inspect_chip` action으로 이웃 die 비교도 가능), 고정
파이프라인·리포트(`0. Chip Summary` 섹션)·답변 첫 줄(`[Chip …] FAIL — Bin 7 · spec 이탈: VTH_P1 · 인접 die 불량 9/12 …`)에
동일하게 반영된다. 라이브 검증에서 결론 첫 문장이 "대상 chip은 진성 불량이 아니라 probe card 접촉 오판정 가능성"으로
chip 단위 판정이 됐다. 같은 작업 중 시뮬레이션 생성기의 두 결함(Gaussian 꼬리로 PASS die의 누설전류가 음수 → 규격 이탈로
보이던 문제, `hash(lot_id)` 시드가 프로세스마다 달라 재현 불가였던 문제)도 수정했다.

## 운영·유지보수 기반 (Phase 8)

5. **운영 지표 + 알림** — `backend/app/quality/ops_metrics.py`, `GET /metrics/ops`, `GET /metrics/alerts`. 이미 기록되는
   Run/Message에서 intent별·일별 **p50/p95 지연, 오류율, LLM 폴백률, LLM 호출 수, 입력/출력/캐시 토큰, 정가 기준 추정 비용**을
   계산한다(각 llm Run에 `input_tokens/output_tokens/cache_read_tokens` 분리 기록). 임계치(`Settings.alert_*`: 폴백률·오류율·
   p95·일일 토큰 예산·주간 만족도(n≥10)·회귀 정확도)를 넘으면 알림이 켜지고 Dashboard 상단 배너에 뜬다.
   `python -m backend.scripts.check_alerts`를 15~60분 주기로 스케줄하면 `ALERT_WEBHOOK_URL`(Slack/Teams incoming webhook)로
   전송되며, 종료 코드(0/1/2)로 헬스 프로브로도 쓸 수 있다.
6. **모델/프롬프트 버전 스탬프** — 모든 답변(`Message.model`, `Message.prompt_version`)과 회귀 평가(`EvalRun`)에
   `core/versions.py`의 `PROMPT_VERSION`과 사용 모델이 찍힌다. 프롬프트·tool 설명·chunking을 바꾸면 버전을 올린다.
   주간 지표의 `versions`로 "정확도가 변한 주에 무엇이 바뀌었는지"를 바로 대조할 수 있다.
7. **지식 운영(Knowledge Ops)** — `backend/app/quality/knowledge_ops.py`, 품질 관리 → 지식 공백 / 문서 현황.
   - **지식 공백**(`GET /knowledge/gaps`): 👎를 기다리지 않고 공백을 찾는다 — 검색 결과 없음, top 유사도 < `RAG_LOW_SIMILARITY`,
     Planner 되물음(`clarify`), 👎(출처 없음/무관/사실 오류)인 지식 질문을 사유와 함께 나열. 같은 주제가 반복되면 문서 추가 대상.
   - **문서 현황**(`GET /knowledge/docs`): 문서별 검색 횟수·마지막 검색·👎 동반 턴 수·담당자·최종 개정일(문서 머리말의
     `담당:`/`최종 개정:` 파싱)과 플래그 `unused`(기간 내 미검색) · `stale`(개정 `KNOWLEDGE_STALE_DAYS` 초과) · `high_down_rate`
     (참고 답변의 30%+가 👎) · `no_owner`. knowledge.search 아티팩트에 chunk별 `similarity`가 함께 저장되므로 사후 분석이 가능하다.

배포 전 확인 예정(설계 논의됨, 미구현): 관리자 토큰/권한, readiness 헬스체크, rate limit, 백업·아티팩트 TTL 정리,
Postgres+작업 큐 전환, 배포 전 회귀평가 게이트 절차, golden hold-out/채점자 보정.

## 아키텍처

```
wafer-ai-orchestrator/
├─ simulation/              # HUB 밖의 가짜 데이터 (REMOTE/LOCAL 시뮬레이션)
│  ├─ generator/             # Faker/numpy 기반 데이터 생성 스크립트
│  ├─ remote_db/             # REMOTE: Yield/EDS DB 시뮬레이션 (SQLite, 진짜 SQL로 조회됨)
│  ├─ local_storage/         # LOCAL: STDF 파싱 결과(Parquet) + 생성된 아티팩트
│  ├─ knowledge_wiki/        # Domain Knowledge wiki 원본 (Markdown)
│  └─ rag_index/             # TF-IDF 벡터 인덱스 (RAG)
└─ backend/                  # HUB (FastAPI + LangGraph 오케스트레이터)
   └─ app/
      ├─ core/                # config, Hub 메타데이터 DB(SQLite: Thread/Run/Artifact/HITL)
      ├─ llm/                 # Claude API 래퍼 (키 없으면 FakeLLMClient로 폴백)
      ├─ rag/                 # TF-IDF 기반 로컬 RAG (임베딩 서버/외부 API 불필요)
      ├─ tools/               # 설계서 6장 Tools 10종 + ontology.lookup
      ├─ skills/               # 설계서 6장 Skills 7종 + similar-failure-analysis
      ├─ hitl/                # 승인 정책 (7.5) + 승인 큐
      ├─ agents/               # 설계서 5장 에이전트 레지스트리
      ├─ orchestrator/         # LangGraph StateGraph (Planner → 라우팅 → 실행 → 종합)
      └─ api/                  # REST API (화면 7장 필드에 맞춘 응답)
```

**왜 이 구조인가**: `simulation/`은 `backend/`(core agent) 밖에 분리되어 있습니다. Hub 자체 메타데이터(Thread/Run/Artifact
Index)만 core agent 내부 DB(`backend/hub_db/hub.sqlite`)에 두고, REMOTE Yield DB·LOCAL STDF 저장소·Knowledge wiki는
별도 시뮬레이션 레이어로 분리했습니다. 나중에 실제 시스템(Yield DB, Tester 서버, RAG 인프라)으로 교체할 때
`backend/app/tools/*.py`의 인터페이스는 그대로 두고 `simulation/` 쪽 연결만 바꾸면 됩니다.

## 빠른 시작

백엔드(FastAPI)와 프론트엔드(React)를 각각 띄웁니다. **터미널 2개**가 필요합니다.

### 1) 백엔드 — http://127.0.0.1:8000

**Windows (PowerShell)**

```powershell
# 1) 가상환경 생성 (Python 3.11+ 권장)
python -m venv .venv
.\.venv\Scripts\pip install -r requirements.txt

# 2) 가짜 Fab 데이터 생성 (REMOTE Yield DB + LOCAL STDF + Knowledge wiki)
.\.venv\Scripts\python -m simulation.generator.run_generate_all

# 3) RAG 인덱스 빌드
.\.venv\Scripts\python -m backend.scripts.build_rag_index

# 4) (선택) 실제 LLM 응답을 원하면 .env 파일에 ANTHROPIC_API_KEY 설정
copy .env.example .env

# 5) 서버 실행
.\.venv\Scripts\python -m uvicorn backend.app.main:app --reload
```

**macOS / Linux**

```bash
# 1) 가상환경 생성 (Python 3.11+ 권장)
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt

# 2) 가짜 Fab 데이터 생성 (REMOTE Yield DB + LOCAL STDF + Knowledge wiki)
.venv/bin/python -m simulation.generator.run_generate_all

# 3) RAG 인덱스 빌드
.venv/bin/python -m backend.scripts.build_rag_index

# 4) (선택) 실제 LLM 응답을 원하면 .env 파일에 ANTHROPIC_API_KEY 설정
cp .env.example .env

# 5) 서버 실행
.venv/bin/python -m uvicorn backend.app.main:app --reload
```

> 가상환경 경로가 OS마다 다릅니다 — Windows는 `.venv\Scripts\`, macOS/Linux는 `.venv/bin/`. 아래 문서의 모든
> `.\.venv\Scripts\python` 명령은 macOS/Linux에서 `.venv/bin/python`으로 바꿔 읽으세요.

백엔드는 **API 전용**이라 루트 경로에 화면이 없습니다. `GET /`가 404를 내는 것은 정상이며, 상태 확인은
`GET /health`, 대화형 API 문서는 http://127.0.0.1:8000/docs 입니다.

MCP 통합 MVP의 실제 범위, 현재 Agent 연결 제약, 예제 서버 등록/실행 방법은
[DEVELOPER_GUIDE.md](DEVELOPER_GUIDE.md)와 [docs/mcp/](docs/mcp/)를 참고하세요.

### 2) 프론트엔드 — http://localhost:5173

백엔드를 켜 둔 채로, **새 터미널**에서 (Node 20+ 필요):

```bash
cd frontend
npm ci
npm run dev
```

접속 주소는 http://localhost:5173 입니다. `frontend/.env.development`의 `VITE_API_BASE_URL`이 백엔드 주소
(기본 `http://localhost:8000`)를 가리키므로, 백엔드 포트를 바꿨다면 이 값도 함께 수정하세요.

> **`node_modules`는 배포물에 포함하지 마세요.** vite/rolldown/lightningcss는 OS·CPU별 네이티브 바이너리를 쓰기
> 때문에, 다른 PC에서 설치한 `node_modules`를 복사해 오면 `Permission denied`(실행 비트 소실)나 바이너리 로드
> 오류가 납니다. 각자 환경에서 `npm ci`로 설치하면 됩니다 — `package-lock.json`에 Windows/macOS/Linux 바이너리가
> 모두 기록되어 있어 자기 플랫폼용만 정확히 내려받습니다.

`ANTHROPIC_API_KEY`를 설정하지 않으면 `FakeLLMClient`가 자동으로 사용되어 규칙 기반 Planner + 고정 파이프라인으로
동작합니다 — 테스트와 오프라인 데모 경로입니다. 키를 설정하면 위 "Orchestrator 동작 방식"의 agentic 경로가 켜집니다.
`.env`에서 `ANTHROPIC_MODEL`(기본 `claude-opus-5`), `AGENT_MAX_STEPS`(기본 8)를 조정할 수 있습니다.

메모리가 제한된 환경에서 numpy/OpenBLAS가 `Memory allocation failed` 오류를 낼 경우, 서버 실행 전
OpenBLAS 스레드를 1로 제한하세요 — PowerShell은 `$env:OPENBLAS_NUM_THREADS="1"`,
macOS/Linux는 `export OPENBLAS_NUM_THREADS=1` (`backend/app/core/bootstrap.py`가 앱 내부에서는 이미 자동으로 처리합니다).

## 테스트

```powershell
# Windows
.\.venv\Scripts\python -m pytest backend/tests -v
```

```bash
# macOS / Linux
.venv/bin/python -m pytest backend/tests -v
```

`ANTHROPIC_API_KEY` 없이도 전체 스위트(Tool 단위 테스트, Skill 계산 검증, Orchestrator End-to-End, HITL 승인/거부
플로우)가 통과합니다.

## 대표 시나리오로 확인하기

서버 실행 후:

```powershell
$base = "http://127.0.0.1:8000"
$thread = Invoke-RestMethod -Method Post "$base/threads" -Body ([Text.Encoding]::UTF8.GetBytes('{"title":"수율 분석"}')) -ContentType "application/json; charset=utf-8"
$body = [Text.Encoding]::UTF8.GetBytes('{"message":"LOT ABC123 7월 수율 왜 떨어졌어?"}')
Invoke-RestMethod -Method Post "$base/threads/$($thread.id)/messages" -Body $body -ContentType "application/json; charset=utf-8"
Invoke-RestMethod "$base/threads/$($thread.id)/runs"        # Run Inspector (7.2)
Invoke-RestMethod "$base/threads/$($thread.id)/artifacts"   # Workspace (7.3)
```

macOS / Linux:

```bash
base=http://127.0.0.1:8000
tid=$(curl -s -X POST "$base/threads" -H 'Content-Type: application/json' \
  -d '{"title":"수율 분석"}' | python3 -c 'import sys,json;print(json.load(sys.stdin)["id"])')
curl -s -X POST "$base/threads/$tid/messages" -H 'Content-Type: application/json' \
  -d '{"message":"LOT ABC123 7월 수율 왜 떨어졌어?"}'
curl -s "$base/threads/$tid/runs"               # Run Inspector (7.2)
curl -s "$base/threads/$tid/artifacts"          # Workspace (7.3)
```

설계서 9장 시나리오(Yield DB 조회 → STDF 파싱 → Bin Pareto → Wafer Map 패턴 분류 → Knowledge 검색 →
Site Correlation → 종합 해석)가 실제 Run으로 하나씩 기록되는 것을 `runs` 응답에서 확인할 수 있습니다.

HITL 데모: `"temp_analysis 임시 데이터 삭제해줘"` 를 보내면 `status: awaiting_approval` 로 멈추고,
`POST /hitl/{approval_id}/resolve {"approved": true}` 호출 시 실제 삭제가 실행됩니다 (LangGraph `interrupt()`
기반 실제 일시정지/재개 — mock이 아닙니다).

## API 요약

| 엔드포인트 | 대응 화면 |
|---|---|
| `POST/GET /threads`, `POST /threads/{id}/messages` | 2. Chat |
| `POST /threads/{id}/messages/stream` (SSE) | 2. Chat — Tool 실행 카드가 순차적으로 뜨는 스트리밍 버전 |
| `GET /threads/{id}/runs`, `GET /runs/{id}` | 3. Run Inspector |
| `GET /threads/{id}/artifacts`, `GET /artifacts/{id}`, `GET /artifacts/{id}/file` | 4. Workspace (마지막 엔드포인트는 wafer map 이미지/DOCX 리포트 파일 다운로드) |
| `GET /agents`, `GET /agents/{id}` | 5. Agent |
| `GET /hitl/pending`, `POST /hitl/{id}/resolve` | 6. HITL 승인 |
| `GET /runtime/status` | 7. Local Runtime |
| `GET /dashboard/summary` | 8. Dashboard |
| `GET /ontology/test-items`, `GET /ontology/test-items/{name}` | Test Item Ontology 조회 |
| `POST /messages/{id}/feedback` (rating·reason·comment), `GET /threads/{id}/feedback`, `GET /messages/{id}/provenance` | 사용자 만족도 로그 + 답변 근거 |
| `GET/POST /golden-dataset`, `PUT /golden-dataset/{id}`, `POST …/approve`, `POST …/apply` | 👎 검수 큐 → Golden Dataset → 지식 DB 반영 (품질 관리 화면) |
| `GET /metrics/weekly` | 주간 만족도/응답률/사유 분포/4주 이동 추세 + 회귀평가 정확도 (Dashboard) |
| `POST /evaluation/run`, `GET /evaluation/runs[/{id}]` | Golden dataset 회귀 평가 실행/조회 (품질 관리 → 회귀 평가) |
| `GET /metrics/ops`, `GET /metrics/alerts` | 운영 지표(지연/오류/폴백/토큰/캐시/비용) + 임계치 알림 (Dashboard 상단) |
| `GET /knowledge/gaps`, `GET /knowledge/docs` | 지식 공백 후보 / 문서 건강 리포트 (품질 관리 → 지식 공백·문서 현황) |
| `POST /data/analyze` | Raw test data 업로드(CSV/JSON) 분석 — Chat의 "CSV 업로드" 모드가 호출, 결과는 해당 thread의 Message/Artifact로 기록 |
| `GET /tools/lot-ids` | Tool 실행 페이지 / Chat ToolComposer 드롭다운용 LOT 목록 |

## Test Item Ontology (Phase 2)

`simulation/generator/catalog.py`의 `TestItemDef`에 대분류/중분류·definition/mechanism이 추가되었고,
`BIN_SIGNATURE_TEST`(어떤 test item이 어떤 Bin의 원인인지 매핑)를 역으로 계산한 `TEST_ITEM_RELATED_BINS`로
"이 test item이 어떤 fail mode를 screen하는지"를 구조화했습니다. 이 데이터는 두 곳에 이중 표현됩니다:

- **구조화**: REMOTE Yield DB `test_item` 테이블(`ontology.lookup` Tool이 SQL로 조회)
- **Wiki**: `knowledge_wiki/test_item_ontology/*.md` (RAG로 의미 검색 가능)

`similar-failure-analysis` Skill이 `ontology.lookup` + `knowledge.search` 결과를 조합해 "이 test item이
실패하면 어떤 과거 유사 사례가 있었는지"를 알려주며, `yield_analysis_node`에 자동으로 포함되어 있어
"LOT ABC123 수율 왜 떨어졌어?" 같은 질문의 답변에 유사 불량 정보가 자연히 녹아듭니다.

## 사용자 피드백 + Golden Dataset (Phase 3)

Hub DB에 `message_feedback`(👍/👎 + 코멘트), `golden_dataset_entries`(Bad 답변 → 사람이 정답을 붙인 평가/
파인튜닝용 데이터) 테이블을 추가했습니다. Golden Dataset 등록 시 `source_message_id`(Bad 답변인 assistant
메시지)만 넘기면 바로 앞의 user 메시지를 자동 조회해 `user_question`/`bad_answer`를 채워줍니다(나중에 export할
때 대화를 다시 조인할 필요 없음). `POST /golden-dataset/{id}/approve`로 draft → approved 상태 전이.
`GET /dashboard/summary`의 `domain_kpis`에 `positive/negative_feedback_count`, `golden_dataset_size`가
추가되어 8번 Dashboard 화면에서 바로 노출 가능합니다.

## Domain Knowledge Wiki (LLM Wiki)

`simulation/knowledge_wiki/`의 마크다운 문서들은 단순 RAG 코퍼스가 아니라 **타입·출처·신뢰도가 부여된 위키**입니다.
엔진은 `backend/app/wiki/`에 있고, 문서 자체는 시뮬레이션 레이어에 남겨 두어 나중에 실제 Confluence/SharePoint
export로 교체할 수 있습니다.

### 1) frontmatter 계약

모든 문서는 YAML 헤더를 갖습니다 (`backend/app/wiki/schema.py`가 어휘를 정의).

```yaml
---
title: 테스트 전산 에러 — E-2003 Site Contact Check Failure
type: runbook            # concept | reference | runbook | case | query
tags: [error-code, E-2003, severity-high]
source_status: official  # official | primary | compiled-research | verified-operation
confidence: high         # high | medium | low
---
```

`source_status`와 `confidence`가 핵심입니다. 종결된 8D 사례(효과 검증까지 완료)는 `verified-operation`/`high`,
D7 재발방지 검증이 없는 부분 리포트는 같은 `verified-operation`이라도 `confidence: medium`으로 낮춰 기록합니다.
이 차이가 답변 문장의 어조를 바꿉니다 — 아래 3)을 보세요.

### 2) 위키링크 그래프

문서는 `[[system_errors/E-2003_Site_Contact_Check_Failure]]` 형식으로 서로를 참조하고, 각 문서 끝의 `## 관련 문서`
섹션이 이를 모읍니다. `knowledge.search`는 최상위 검색 결과의 이웃 문서 1~2건을 함께 끌어와(`expand_links=True`),
같은 질의어를 다시 검색하는 대신 **문서 작성자가 그어 둔 연결**을 따라갑니다.

```bash
python -m backend.scripts.wiki_index   # index.md 재생성 (타입별 목차 + 신뢰도 표)
python -m backend.scripts.wiki_lint    # 깨진 링크·필수 필드 누락 검사 (오류 시 exit 1)
```

lint는 깨진 위키링크와 허용되지 않은 `confidence`/`type` 값을 **오류**로, frontmatter 누락과 고립 문서를 경고로
보고합니다. 답변 경로가 각 문서의 라벨을 그대로 사용자에게 인용하므로, 라벨이 없거나 깨진 문서는 곧 잘못된
신뢰도로 인용된다는 뜻입니다. `run_generate_all`이 문서를 생성한 뒤 자동으로 index 생성 + lint를 수행합니다.

### 3) 하이브리드 검색 (BM25 × 벡터)

`backend/app/rag/`가 두 신호를 섞습니다.

| | 담당 | 강점 |
|---|---|---|
| 키워드 | BM25 (`bm25.py`) | `E-2003`, `CONT_RES`, `LOT-7Q88` 같은 **정확한 식별자** |
| 벡터 | TF-IDF char_wb n-gram 코사인 (`vector_store.py`) | 표현이 다른 문장 간 유사도 |

각 점수를 질의 단위로 max 정규화한 뒤 `키워드 × 0.6 + 벡터 × 0.4`로 합산합니다 (`Settings.rag_keyword_weight`).
토크나이저는 한국어 조사가 영문 용어에 그대로 붙는 문제(`STDF가`, `Bin7이`)를 스크립트 경계로 분리해 처리합니다.

> **주의**: `KnowledgeHit.distance`는 하이브리드 점수가 아니라 **원본 코사인**(`1 - cosine`)을 유지합니다.
> `knowledge_ops`가 여기서 나온 `similarity`를 절대 척도로 읽어 지식 갭을 탐지하는데(`Settings.rag_low_similarity`),
> 정규화된 하이브리드 점수는 모든 질의에서 1위를 ~1.0으로 만들어 그 신호를 없애기 때문입니다.
> 순위는 `score`, 갭 탐지는 `distance`가 담당합니다.

### 4) 답변에 신뢰도 싣기

`backend/app/llm/citations.py`가 검색 결과를 사용자 표시용 인용과 모델 프롬프트 블록으로 렌더링합니다.
모델에는 문서마다 라벨이 붙어 전달되고, "신뢰도 중간/낮음 문서는 한정해서 서술하라"는 규칙이 함께 주어집니다.
실제 답변에서 모델은 근거를 이렇게 분리합니다:

```
## 1. 메커니즘 근거 (공식 문서)
- Bin7은 "Param High Edge" 로 정의되어 있습니다. (bin_definitions/bin_spec_v3.md ...)

## 2. 현장 사례 근거 (8D, 신뢰도 높음)
- LOT-7Q88, LOT-6R14 두 건 모두 동일 패턴으로 종결된 사례가 있습니다.
```

`Settings.rag_min_confidence`를 설정하면 그보다 낮은 신뢰도의 문서는 아예 답변 근거에서 제외됩니다.

### 5) 위키로 되돌아오는 경로

👎 받은 답변을 전문가가 교정·승인하면 `backend/app/rag/golden.py`가 이를
`knowledge_wiki/golden/`에 `type: query` / `verified-operation` / `high` 문서로 기록하고, 근거 문서를 위키링크로
연결한 뒤 인덱스를 재빌드합니다. 위키가 운영 중에 자라나는 유일한 경로입니다.

### 6) 디렉토리 소유권 — 손으로 편집해도 되는 곳

| 디렉토리 | 주인 | 편집 |
|---|---|---|
| `bin_definitions/` `test_program_specs/` `test_item_ontology/` `equipment_manuals/` `system_errors/` `issue_reports/` `glossary.md` | 생성기 | ❌ `run_generate_all`이 덮어씀 — **생성기 코드를 고칠 것** |
| `golden/` | 런타임 (`rag/golden.py`) | ❌ 👎 교정 승인 시 자동 기록 |
| `index.md` | `scripts/wiki_index` | ❌ 자동 생성 |
| `raw/` `concepts/` `runbooks/` `cases/` | **사람** | ✅ 자유롭게 작성 |

생성물에는 frontmatter에 `generated: true`가 찍혀 있습니다. Obsidian의 Properties 패널에서 바로 보이므로, 편집해도
다음 재생성 때 사라지는 문서인지 열자마자 알 수 있습니다. 새 사례는 `issue_reports/`가 아니라 `cases/`에 쓰세요.

### 7) 지식 추가 워크플로 (Obsidian + Web Clipper)

볼트는 `simulation/knowledge_wiki/`를 엽니다(저장소 루트를 열면 `node_modules`까지 인덱싱됩니다).
**Settings → Files and links**에서 `New link format` = **Absolute path in vault**, `Use [[Wikilinks]]` = 켜기.
파일명만 쓰는 기본 설정은 이름이 겹치는 순간(`concepts/CONT_RES` vs `test_item_ontology/CONT_RES`) 깨진 링크로
판정됩니다.

```
1. 클리핑   Web Clipper → raw/          (원문, 불변, 검색 색인 제외)
2. 정리본   concepts/ 또는 runbooks/에 작성, sources:에 raw 문서와 URL을 인용
3. 링크     기존 문서와 [[연결]] 2~5개, 모순되는 내용은 본문에 명시
4. 검사     python -m backend.scripts.wiki_lint
5. 목차     python -m backend.scripts.wiki_index
6. 재색인   python -m backend.scripts.build_rag_index   ← 이걸 해야 챗봇이 안다
```

**파일 감시자가 없으므로 6번은 수동입니다.** Obsidian에서 저장만 하면 문서는 보이지만 챗봇은 모르는 상태가 됩니다.
`wiki_lint`는 오류 시 exit 1이므로 `&&`로 이으면 깨진 링크가 있을 때 색인이 중단됩니다. 재색인 후 **서버 재시작은
필요 없습니다** — `get_vector_store()`가 인덱스 파일의 mtime을 확인해 바뀌었으면 다시 읽습니다.

`raw/`가 검색에서 제외되는 이유는 실측입니다 — 제외 전에는 클리핑한 개인 블로그 글이 "프로브 카드 교체 주기" 질문에서
**효과 검증까지 끝난 8D 리포트를 제치고 1위**로 올라왔습니다. 원문은 보관하고 해석은 정리본에만 둡니다. 정리본 없이
클리핑만 있는 문서는 lint가 "정리본이 없음"으로 잡아 줍니다.

**confidence 판단 기준** — 전부 `high`로 매기면 필드가 무의미해집니다.

| 값 | 기준 |
|---|---|
| `high` | 사내 공식 스펙, 효과 검증까지 끝난 사례 |
| `medium` | 원인은 규명됐으나 재발방지 검증 없음, 1회성 관찰 |
| `low` | 미검증 클리핑, 추정, 외부 의견 |

## RAG — 테스트 전산 에러/조치 (Phase 3)

`knowledge_wiki/system_errors/`에 테스터 소프트웨어/통신/계측 레벨 에러 7종(GPIB 통신 타임아웃, Site 접촉 실패,
Calibration 체크섬 오류 등)을 에러코드-원인-조치 형식으로 추가했습니다. 기존 `equipment_manuals`(장비 유지보수
일반)·`issue_reports`(Bin/수율 8D 원인분석)와 구분되는 세 번째 트러블슈팅 카테고리입니다.

## 이번 Phase 범위

구현됨: Orchestrator/Domain Knowledge/Test Data Analysis/Smart Report Agent, Tools 11종(ontology.lookup 포함),
Skills 8종(similar-failure-analysis 포함), Test Item Ontology, 사용자 피드백/Golden Dataset, RAG 시스템 에러
카테고리, HITL(LangGraph interrupt), Run/Artifact 추적, RAG(TF-IDF), REST API 전체(SSE 스트리밍 채팅·아티팩트
파일 다운로드·전역 에러 핸들러 포함). 26 tests pass.

다음 단계(미구현): React 프론트엔드(화면 7장 UI), Anomaly Watch Agent(설계서 자체가 P4/확장으로 분류), 실제
GPU 패턴 분류 모델(현재 rule-based로 대체 — 설계서 12장 권고사항). DB의 시뮬레이션 데이터는 필요 시 수시로
보강 예정(사용자 확인 사항).

## 요구사항 갭 메우기 (Phase 4)

Test Data Analysis Agent가 "LOT 단위 자동 분석"만 지원하고, 장비(tester)별 비교·사용자 데이터 직접 입력·
chip 단위 분석 진입점이 비어 있던 갭을 메웠다:

- **Tester(장비)별 차이 분석**: 기존에는 `tester_id`가 Lot 전체에 1개만 배정돼 Lot 내부 비교가 불가능했다.
  Wafer 단위 라운드로빈으로 재구성(`fab_data_generator.py`)하고, 신규 `tester-correlation` Skill이
  장비별 fail rate + 측정 drift를 계산해 `yield_analysis_node`와 Smart Report에 자동 포함된다.
- **Raw data 업로드/직접 입력**: `POST /data/analyze` — CSV 업로드 또는 JSON rows로 사용자가 직접 데이터를
  넣으면, 시뮬레이션에서 수집한 데이터와 동일한 Skill(`basic-stats`/`parametric-analysis`/
  `site-correlation`/`tester-correlation`)로 분석된다. 채팅(LLM) 없이 순수 REST로 동작.
- **날짜 기준 LOT 조회**: 신규 Tool `yield_db.list_lots_by_date` + `GET /data/lots?date_from=&date_to=`.
- **불량 chip id 진입점**: `chip_id`(`{lot}_{wafer}_D{x}_{y}`) 컬럼을 die 레벨 데이터에 추가하고, 신규
  Tool `stdf.find_chip` + Planner의 chip_id 패턴 인식으로 chip id 하나만 입력해도 수집→분석→리포트
  (`chip_analysis` intent, `smart_report_node` 체인 재사용)가 자동 실행된다.
- **Lot 비교**: 그동안 어디에도 연결되지 않았던 `lot_comparison` Skill을
  `GET /data/lots/compare?lot_a=&lot_b=`로 REST 노출.

Tools 4종(`data.import_table`, `yield_db.list_lots_by_date`, `stdf.find_chip`, 기존 `data.export_table`
경로 유지), Skills 3종(`tester-correlation`, `basic-stats`, `lot-comparison` 연결) 추가.

## Tool 실행 페이지 → Chat에서 실행 (Phase 5)

`/tools` 화면은 tool 타일(한 행 5개, 좌측 정렬 — tool이 계속 추가되는 것을 전제)을 **선택만** 하는 곳이다.
각 타일에는 그 작업을 실제로 수행하는 executor agent(Agent 화면 7.4의 항목)가 표기된다 — Tool 화면은
"사용자가 시키는 작업(workflow)", Agent 화면은 "그 작업을 실행하는 주체와 tool 바인딩/실행 위치"를 보여주는
서로 다른 축이다. Agent 목록은 Core Agent(Domain Knowledge Chatbot — 기존 Orchestrator + Domain Knowledge
Agent 통합) / Test Data Analysis Agent / Smart Report Agent 3개.
타일을 누르면 `/chat`으로 이동하면서 `ToolComposer`(구조화된 파라미터 폼: LOT 드롭다운·날짜·wafer/die 좌표·
CSV 파일)가 채팅 입력창 위에 열리고, "실행"을 누르면 Planner가 인식하는 자연어 명령
(예: `LOT ABC123 데이터 수집해줘`, `chip ABC123_W01_D0_0 불량 분석하고 리포트 만들어줘`,
`LOT ABC123 vs LOT LOT-9F21 비교해줘`)을 조립해 **일반 채팅과 완전히 동일한 SSE 경로**로 보낸다.
따라서 Run 카드 스트리밍·HITL·Run Inspector·Workspace 기록이 전부 동일하게 동작하고, 사용자가 같은 문장을
직접 타이핑해도 결과가 같다(REST로 tool을 따로 실행하는 경로는 두지 않았다).

이를 위해 Planner에 `data_gathering`(수집 키워드 + LOT/날짜범위 `YYYY-MM-DD ~ YYYY-MM-DD`)과
`lot_comparison`(LOT 2개 + 비교 키워드) intent를 추가했고, 턴 완료 시 `service._handle_result`가
그 턴의 Run들이 만든 Artifact 목록을 `artifacts`로 함께 반환한다 → Chat 화면이 답변 말풍선 아래에
Table preview/이미지/CSV·HTML 다운로드 카드를 인라인으로 렌더링한다(`ArtifactPreviewCard`).
CSV 업로드만은 SSE가 텍스트 전용이라 `POST /data/analyze`를 `thread_id`와 함께 호출하며, 이 엔드포인트도
user/assistant Message와 Artifact를 같은 thread에 남겨 이력이 동일하게 유지된다. 39 tests pass.
