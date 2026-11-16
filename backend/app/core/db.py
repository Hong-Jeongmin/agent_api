"""Hub metadata store (design doc section 4: Thread / Run / Artifact / Knowledge,
plus Agent config and HITL approvals). This is the one database that genuinely
belongs inside the core agent (Hub), unlike the REMOTE/LOCAL simulation data.
"""

from __future__ import annotations

import json
import uuid
from datetime import datetime, timezone

from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Integer, String, Text, create_engine
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column, sessionmaker

from backend.app.core.config import get_settings


def _uuid() -> str:
    return uuid.uuid4().hex[:12]


def _now() -> datetime:
    return datetime.now(timezone.utc)


class Base(DeclarativeBase):
    pass


class Thread(Base):
    __tablename__ = "threads"

    id: Mapped[str] = mapped_column(String, primary_key=True, default=_uuid)
    title: Mapped[str] = mapped_column(String, default="New Session")
    # chat | eval — eval threads are created by the regression evaluator and
    # excluded from user-facing metrics (they are not real user traffic)
    kind: Mapped[str] = mapped_column(String, default="chat")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_now)


class Message(Base):
    __tablename__ = "messages"

    id: Mapped[str] = mapped_column(String, primary_key=True, default=_uuid)
    thread_id: Mapped[str] = mapped_column(String, ForeignKey("threads.id"), index=True)
    role: Mapped[str] = mapped_column(String)  # user / assistant
    content: Mapped[str] = mapped_column(Text)
    # Links an answer to the Runs/Artifacts that produced it (provenance: which
    # knowledge chunks were retrieved, tokens, latency) — the basis for 👎 log
    # analysis and the golden-dataset review queue.
    turn_id: Mapped[str] = mapped_column(String, default="", index=True)
    intent: Mapped[str] = mapped_column(String, default="")
    # what produced this answer — lets a quality change be attributed to a
    # model swap vs a prompt edit vs a wiki change
    model: Mapped[str] = mapped_column(String, default="")
    prompt_version: Mapped[str] = mapped_column(String, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_now)


class Run(Base):
    """One executed step (LLM / Tool / Skill) within a thread turn — 7.2 Run Inspector."""

    __tablename__ = "runs"

    id: Mapped[str] = mapped_column(String, primary_key=True, default=_uuid)
    thread_id: Mapped[str] = mapped_column(String, ForeignKey("threads.id"), index=True)
    turn_id: Mapped[str] = mapped_column(String, index=True)  # groups runs belonging to one user turn
    step_index: Mapped[int] = mapped_column(Integer)
    kind: Mapped[str] = mapped_column(String)  # llm | tool | skill
    name: Mapped[str] = mapped_column(String)  # e.g. yield_db.query, bin-pareto, Planner
    agent: Mapped[str] = mapped_column(String, default="")
    location: Mapped[str] = mapped_column(String)  # HUB | LOCAL | REMOTE
    status: Mapped[str] = mapped_column(String, default="running")  # running|success|error|awaiting_approval|rejected
    input_json: Mapped[str] = mapped_column(Text, default="{}")
    output_summary: Mapped[str] = mapped_column(Text, default="")
    error: Mapped[str] = mapped_column(Text, default="")
    duration_ms: Mapped[float] = mapped_column(Float, default=0.0)
    started_at: Mapped[datetime] = mapped_column(DateTime, default=_now)
    tokens_used: Mapped[int] = mapped_column(Integer, default=0)  # input + output (kept for compatibility)
    input_tokens: Mapped[int] = mapped_column(Integer, default=0)
    output_tokens: Mapped[int] = mapped_column(Integer, default=0)
    cache_read_tokens: Mapped[int] = mapped_column(Integer, default=0)  # prompt-cache hits — cost lever

    def input(self) -> dict:
        return json.loads(self.input_json or "{}")


class Artifact(Base):
    """Design doc 7.3 Workspace table fields."""

    __tablename__ = "artifacts"

    id: Mapped[str] = mapped_column(String, primary_key=True, default=_uuid)
    thread_id: Mapped[str] = mapped_column(String, ForeignKey("threads.id"), index=True)
    run_id: Mapped[str] = mapped_column(String, default="")
    name: Mapped[str] = mapped_column(String)
    kind: Mapped[str] = mapped_column(String)  # Table | Image | File | JSON
    created_by: Mapped[str] = mapped_column(String)  # Tool | Skill | Agent | Upload
    created_by_name: Mapped[str] = mapped_column(String, default="")
    row_count: Mapped[int] = mapped_column(Integer, default=0)
    size_bytes: Mapped[int] = mapped_column(Integer, default=0)
    location: Mapped[str] = mapped_column(String, default="LOCAL")  # LOCAL | HUB
    path: Mapped[str] = mapped_column(String, default="")
    preview_json: Mapped[str] = mapped_column(Text, default="[]")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_now)


class HitlApproval(Base):
    """Design doc 7.5 Tool execution approval queue."""

    __tablename__ = "hitl_approvals"

    id: Mapped[str] = mapped_column(String, primary_key=True, default=_uuid)
    thread_id: Mapped[str] = mapped_column(String, ForeignKey("threads.id"), index=True)
    run_id: Mapped[str] = mapped_column(String, default="")
    tool_name: Mapped[str] = mapped_column(String)
    location: Mapped[str] = mapped_column(String)
    risk_level: Mapped[str] = mapped_column(String)  # Low | Medium | High
    reason: Mapped[str] = mapped_column(String, default="")
    request_summary: Mapped[str] = mapped_column(Text, default="")
    params_json: Mapped[str] = mapped_column(Text, default="{}")
    status: Mapped[str] = mapped_column(String, default="pending")  # pending|approved|rejected
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_now)
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)


class RuntimeAgent(Base):
    """A workstation process enrolled with the Hub to execute LOCAL-permission
    Tool/MCP calls near the engineer's data (design doc 7.6 Local Runtime,
    split-process version — see docs/mcp/LOCAL_AGENT_DESIGN.md).

    Not to be confused with `backend/app/agents/registry.py`'s `AgentDef`
    (Core Agent / Test Data Analysis Agent / Smart Report Agent) — that is
    an execution-boundary concept (design doc 5.2/7.4); this is a physical
    workstation process. Same English word, unrelated things.

    status: enrolled (just registered, never leased a job) -> online (recent
    heartbeat) -> offline (heartbeat went stale) -> online again on resume.
    `disabled` is an admin kill switch independent of heartbeat state — it
    is checked on every lease attempt and blocks new leases immediately,
    without touching jobs already leased/acked."""

    __tablename__ = "runtime_agents"

    id: Mapped[str] = mapped_column(String, primary_key=True, default=_uuid)
    owner: Mapped[str] = mapped_column(String, default="")  # free text until an auth/org model exists
    hostname: Mapped[str] = mapped_column(String, default="")
    status: Mapped[str] = mapped_column(String, default="enrolled")  # enrolled|online|offline|disabled
    enrolled_at: Mapped[datetime] = mapped_column(DateTime, default=_now)
    last_heartbeat_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)


class RuntimeJob(Base):
    """One dispatched Tool/MCP call routed to a specific RuntimeAgent via the
    long-polling job-lease channel (docs/mcp/LOCAL_AGENT_DESIGN.md). Not yet
    created by the agentic analysis loop — today's LOCAL dispatch still runs
    in-process via backend/app/mcp/stdio.py. This table and its API are
    exercised directly by backend/tests/test_runtime_agents.py and manual
    calls while the real Windows Agent and the loop integration are absent.

    status: pending -> leased -> acked -> completed | failed
                 ^        |                   |
                 +--------+ (lease expiry, no ack -> back to pending)
                          acked --(no result within job timeout)--> timeout
    """

    __tablename__ = "runtime_jobs"

    id: Mapped[str] = mapped_column(String, primary_key=True, default=_uuid)
    agent_id: Mapped[str] = mapped_column(String, ForeignKey("runtime_agents.id"), index=True)
    server_id: Mapped[str] = mapped_column(String, default="")  # MCP server identity, e.g. "wati_demo"
    tool_name: Mapped[str] = mapped_column(String)  # original (non-namespaced) tool name
    arguments_json: Mapped[str] = mapped_column(Text, default="{}")
    thread_id: Mapped[str] = mapped_column(String, default="")  # optional correlation to a chat turn
    run_id: Mapped[str] = mapped_column(String, default="")
    # pending|leased|acked|completed|failed|timeout|agent_offline
    status: Mapped[str] = mapped_column(String, default="pending")
    result_json: Mapped[str] = mapped_column(Text, default="null")
    error: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_now)
    leased_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    lease_expires_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    acked_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)


class McpPackage(Base):
    """A versioned, independently submitted MCP server package
    (docs/mcp/PACKAGE_SUBMISSION.md) — the developer-facing counterpart to
    the reviewed static entry in backend/app/mcp/registry.json. One row per
    submitted version; a version is immutable once submitted (resubmitting
    the same server_id+version is rejected at the manifest-check step —
    bump the version instead).

    status: submitted -> validated -> approved -> enabled ; or rejected
            (from submitted/validated) / disabled (from enabled, back to approved) ;
            validation failures: invalid_manifest | namespace_conflict |
            discovery_failed | invalid_schema | contract_violation |
            smoke_failed | hash_mismatch
            (discovery_failed/invalid_schema match MCP_ARCHITECTURE.md's
            observable failure states; contract_violation is the Tool Contract
            check — docs/mcp/TOOL_CONTRACT.md).

    manifest_json also carries the submission form's `domain_category` and
    declared `tools` (name/params/finding_key) for the admin review panel."""

    __tablename__ = "mcp_packages"

    id: Mapped[str] = mapped_column(String, primary_key=True, default=_uuid)
    server_id: Mapped[str] = mapped_column(String, index=True)
    version: Mapped[str] = mapped_column(String)
    namespace: Mapped[str] = mapped_column(String)
    owner: Mapped[str] = mapped_column(String, default="")  # free text until an auth/org model exists
    permission_class: Mapped[str] = mapped_column(String, default="read_only")
    description: Mapped[str] = mapped_column(Text, default="")
    storage_dir: Mapped[str] = mapped_column(String, default="")  # one dir per server_id/version
    entrypoint_rel_path: Mapped[str] = mapped_column(String, default="server.py")
    sha256: Mapped[str] = mapped_column(String, default="")  # pinned at validation, re-checked on every spawn
    manifest_json: Mapped[str] = mapped_column(Text, default="{}")
    discovered_tools_json: Mapped[str] = mapped_column(Text, default="[]")  # cached tools/list from validation
    status: Mapped[str] = mapped_column(String, default="submitted")
    validation_log: Mapped[str] = mapped_column(Text, default="")
    reject_reason: Mapped[str] = mapped_column(Text, default="")
    approved_by: Mapped[str] = mapped_column(String, default="")
    submitted_at: Mapped[datetime] = mapped_column(DateTime, default=_now)
    validated_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    approved_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    enabled_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)


class MessageFeedback(Base):
    """사용자 활용도/만족도 로그 — assistant 답변 하나에 대한 평가."""

    __tablename__ = "message_feedback"

    id: Mapped[str] = mapped_column(String, primary_key=True, default=_uuid)
    message_id: Mapped[str] = mapped_column(String, ForeignKey("messages.id"), index=True)
    thread_id: Mapped[str] = mapped_column(String, ForeignKey("threads.id"), index=True)
    rating: Mapped[str] = mapped_column(String)  # up | down
    # Why the user disliked it — makes weekly log analysis possible.
    # incorrect | no_source | incomplete | irrelevant | slow | other | ""
    reason: Mapped[str] = mapped_column(String, default="")
    comment: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_now)


FEEDBACK_REASONS = ("incorrect", "no_source", "incomplete", "irrelevant", "slow", "other")
GOLDEN_ROOT_CAUSES = ("missing_knowledge", "retrieval_miss", "generation_error", "ambiguous_question")


class GoldenDatasetEntry(Base):
    """Bad 답변(rating=down)으로부터 사람이 정답을 붙여 만드는 평가/파인튜닝용 데이터셋.
    user_question/bad_answer는 등록 시점 Message에서 복사해 비정규화 — 나중에 export할 때
    원본 대화를 다시 조인할 필요가 없도록. 👎 시 자동으로 draft가 생성되고(검수 큐), 검수자가
    root_cause를 고르고 답을 교정한 뒤 approve → apply(위키 문서화 + RAG 재빌드 + 검증 답변 캐시)."""

    __tablename__ = "golden_dataset_entries"

    id: Mapped[str] = mapped_column(String, primary_key=True, default=_uuid)
    source_message_id: Mapped[str] = mapped_column(String, ForeignKey("messages.id"), index=True)
    thread_id: Mapped[str] = mapped_column(String, ForeignKey("threads.id"), index=True)
    user_question: Mapped[str] = mapped_column(Text)
    bad_answer: Mapped[str] = mapped_column(Text)
    corrected_answer: Mapped[str] = mapped_column(Text, default="")
    reviewer: Mapped[str] = mapped_column(String, default="")
    status: Mapped[str] = mapped_column(String, default="draft")  # draft | approved | applied
    tags: Mapped[str] = mapped_column(String, default="")
    feedback_reason: Mapped[str] = mapped_column(String, default="")
    # missing_knowledge | retrieval_miss | generation_error | ambiguous_question | ""
    root_cause: Mapped[str] = mapped_column(String, default="")
    # what the bot retrieved when it produced the bad answer — the reviewer sees what the bot saw
    retrieved_sources_json: Mapped[str] = mapped_column(Text, default="[]")
    # comma-separated wiki paths that *should* answer this question (for retrieval hit-rate eval)
    expected_sources: Mapped[str] = mapped_column(String, default="")
    applied_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_now)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=_now)


class KnowledgeDraft(Base):
    """ENGR가 쓰고 관리자가 승인해야 위키에 들어가는 지식 초안.

    golden_dataset_entries와는 다른 물건이다 — 저쪽은 "이 질문에는 이렇게 답해야 한다"는
    Q&A 한 쌍(`type: query`)이고, 이쪽은 제목·종류·신뢰도·링크를 갖춘 위키 문서 한 편
    (`concept`/`runbook`/`case`)이다. 두 경로 모두 승인 시점에 위키에 기록되고 RAG를
    재빌드하지만, 만들어지는 문서의 모양이 다르므로 테이블을 나눴다.

    필드는 backend/app/wiki/schema.py의 frontmatter 계약과 1:1로 대응한다. 승인 전
    검증(validate_draft)이 실제 wiki lint와 같은 규칙을 쓰므로, 통과한 초안은 반드시
    lint를 통과하는 문서가 된다.

    status: draft -> submitted -> published | rejected (반려는 draft로 되돌아감)
    """

    __tablename__ = "knowledge_drafts"

    id: Mapped[str] = mapped_column(String, primary_key=True, default=_uuid)
    # manual: ENGR가 직접 작성 · feedback: 채팅 답변에서 시작 (source_message_id 보유)
    origin: Mapped[str] = mapped_column(String, default="manual")
    source_message_id: Mapped[str] = mapped_column(String, default="")
    thread_id: Mapped[str] = mapped_column(String, default="")

    # --- frontmatter 계약 ---
    title: Mapped[str] = mapped_column(String, default="")
    category: Mapped[str] = mapped_column(String, default="concepts")   # concepts | runbooks | cases
    doc_type: Mapped[str] = mapped_column(String, default="concept")    # schema.DOC_TYPES
    source_status: Mapped[str] = mapped_column(String, default="compiled-research")
    confidence: Mapped[str] = mapped_column(String, default="medium")
    tags: Mapped[str] = mapped_column(String, default="")               # 쉼표 구분
    sources: Mapped[str] = mapped_column(Text, default="")              # 줄바꿈 구분
    related: Mapped[str] = mapped_column(Text, default="")              # 줄바꿈 구분 wiki slug
    body: Mapped[str] = mapped_column(Text, default="")                 # 본문 markdown

    author: Mapped[str] = mapped_column(String, default="")             # ENGR
    reviewer: Mapped[str] = mapped_column(String, default="")           # 승인/반려한 관리자
    status: Mapped[str] = mapped_column(String, default="draft")
    review_note: Mapped[str] = mapped_column(Text, default="")          # 반려 사유

    doc_path: Mapped[str] = mapped_column(String, default="")           # 승인 후 기록된 위키 경로
    published_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_now)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=_now)


class AnalysisCase(Base):
    """유사불량 분석 이력(case log) — 완료된 yield_analysis/data_analysis 턴마다 1행씩
    자동 기록되어, 다음 유사 불량 분석 시 similar-failure-analysis 스킬이 정적 RAG 위키
    뿐 아니라 '실제 과거 분석 결과'도 함께 조회할 수 있게 한다."""

    __tablename__ = "analysis_cases"

    id: Mapped[str] = mapped_column(String, primary_key=True, default=_uuid)
    thread_id: Mapped[str] = mapped_column(String, ForeignKey("threads.id"), index=True)
    run_id: Mapped[str] = mapped_column(String, default="")
    lot_id: Mapped[str] = mapped_column(String, index=True)
    top_bin_no: Mapped[int] = mapped_column(Integer)
    bin_name: Mapped[str] = mapped_column(String, default="")
    signature_test_name: Mapped[str] = mapped_column(String, default="", index=True)
    category_major: Mapped[str] = mapped_column(String, default="")
    category_minor: Mapped[str] = mapped_column(String, default="")
    pattern: Mapped[str] = mapped_column(String, default="")
    yield_pct: Mapped[float] = mapped_column(Float, default=0.0)
    root_cause_summary: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_now)


class EvalRun(Base):
    """One regression-evaluation run over the approved golden dataset — the
    accuracy trend that is independent of (sparse, biased) user thumbs."""

    __tablename__ = "eval_runs"

    id: Mapped[str] = mapped_column(String, primary_key=True, default=_uuid)
    week: Mapped[str] = mapped_column(String, index=True)  # ISO week, e.g. 2026-W35
    status: Mapped[str] = mapped_column(String, default="running")  # running | completed | failed
    judge_model: Mapped[str] = mapped_column(String, default="")
    model: Mapped[str] = mapped_column(String, default="")  # model under test
    prompt_version: Mapped[str] = mapped_column(String, default="")
    n_entries: Mapped[int] = mapped_column(Integer, default=0)
    accuracy_pct: Mapped[float | None] = mapped_column(Float, nullable=True)  # mean factual score / 2
    retrieval_hit_rate_pct: Mapped[float | None] = mapped_column(Float, nullable=True)
    citation_rate_pct: Mapped[float | None] = mapped_column(Float, nullable=True)
    notes: Mapped[str] = mapped_column(Text, default="")
    started_at: Mapped[datetime] = mapped_column(DateTime, default=_now)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)


class EvalResult(Base):
    __tablename__ = "eval_results"

    id: Mapped[str] = mapped_column(String, primary_key=True, default=_uuid)
    run_id: Mapped[str] = mapped_column(String, ForeignKey("eval_runs.id"), index=True)
    entry_id: Mapped[str] = mapped_column(String, index=True)
    thread_id: Mapped[str] = mapped_column(String, default="")
    turn_id: Mapped[str] = mapped_column(String, default="")
    intent: Mapped[str] = mapped_column(String, default="")
    question: Mapped[str] = mapped_column(Text)
    reference_answer: Mapped[str] = mapped_column(Text)
    bot_answer: Mapped[str] = mapped_column(Text, default="")
    factual_score: Mapped[int] = mapped_column(Integer, default=0)  # 0 wrong/contradicts · 1 partial · 2 matches
    citation_correct: Mapped[bool] = mapped_column(Boolean, default=False)
    retrieval_hit: Mapped[bool] = mapped_column(Boolean, default=False)
    expected_sources: Mapped[str] = mapped_column(String, default="")
    retrieved_sources_json: Mapped[str] = mapped_column(Text, default="[]")
    missing_points_json: Mapped[str] = mapped_column(Text, default="[]")
    hallucinations_json: Mapped[str] = mapped_column(Text, default="[]")
    judge_rationale: Mapped[str] = mapped_column(Text, default="")
    duration_ms: Mapped[float] = mapped_column(Float, default=0.0)
    error: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_now)


class AgentConfigRow(Base):
    """Design doc 7.4 Agent screen — tool bindings per agent."""

    __tablename__ = "agent_configs"

    id: Mapped[str] = mapped_column(String, primary_key=True)
    name: Mapped[str] = mapped_column(String)
    description: Mapped[str] = mapped_column(String, default="")
    status: Mapped[str] = mapped_column(String, default="active")
    tools_json: Mapped[str] = mapped_column(Text, default="[]")


_engine = None
_SessionLocal: sessionmaker | None = None


def init_db() -> None:
    global _engine, _SessionLocal
    settings = get_settings()
    settings.hub_db_path.parent.mkdir(parents=True, exist_ok=True)
    _engine = create_engine(f"sqlite:///{settings.hub_db_path}", connect_args={"check_same_thread": False})
    with _engine.connect() as conn:
        # WAL lets the turn-execution writer and the SSE-polling reader hit
        # the same sqlite file concurrently without "database is locked".
        conn.exec_driver_sql("PRAGMA journal_mode=WAL")
    Base.metadata.create_all(_engine)
    _ensure_columns(_engine)
    _SessionLocal = sessionmaker(bind=_engine, expire_on_commit=False)


def _ensure_columns(engine) -> None:
    """create_all never alters existing tables — add any column the models
    gained since the sqlite file was created (dev-grade forward migration)."""
    with engine.connect() as conn:
        for table in Base.metadata.sorted_tables:
            existing = {row[1] for row in conn.exec_driver_sql(f"PRAGMA table_info({table.name})").fetchall()}
            for col in table.columns:
                if col.name in existing:
                    continue
                coltype = col.type.compile(engine.dialect)
                default = col.default.arg if col.default is not None and not callable(col.default.arg) else None
                ddl = f"ALTER TABLE {table.name} ADD COLUMN {col.name} {coltype}"
                if default is not None:
                    ddl += f" DEFAULT {default!r}"
                conn.exec_driver_sql(ddl)
        conn.commit()


def get_session() -> Session:
    if _SessionLocal is None:
        init_db()
    assert _SessionLocal is not None
    return _SessionLocal()
