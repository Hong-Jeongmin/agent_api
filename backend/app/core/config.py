from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

REPO_ROOT = Path(__file__).resolve().parents[3]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=str(REPO_ROOT / ".env"), env_file_encoding="utf-8", extra="ignore")

    anthropic_api_key: str | None = None
    anthropic_model: str = "claude-opus-5"
    # Max LLM planning iterations in the agentic analysis loop (each may issue
    # several tool calls). Bounds cost/latency; the loop is asked to conclude
    # on the last step.
    agent_max_steps: int = 8

    simulation_dir: Path = REPO_ROOT / "simulation"
    remote_db_path: Path = REPO_ROOT / "simulation" / "remote_db" / "yield_db.sqlite"
    stdf_raw_dir: Path = REPO_ROOT / "simulation" / "local_storage" / "stdf_raw"
    artifacts_dir: Path = REPO_ROOT / "simulation" / "local_storage" / "artifacts"
    knowledge_wiki_dir: Path = REPO_ROOT / "simulation" / "knowledge_wiki"
    rag_index_dir: Path = REPO_ROOT / "simulation" / "rag_index"

    hub_db_path: Path = REPO_ROOT / "backend" / "hub_db" / "hub.sqlite"

    # HITL policy thresholds (design doc 7.5)
    hitl_large_query_rows: int = 1_000_000
    hitl_large_download_bytes: int = 5 * 1024 * 1024 * 1024

    local_runtime_id: str = "LOCAL-RUNTIME-01"

    # --- Runtime Agent job-lease channel (docs/mcp/LOCAL_AGENT_DESIGN.md) ---
    # How long a lease holds a job before an un-ack'd job reverts to pending
    # (visibility-timeout style reclaim — covers a crashed/disconnected Agent).
    runtime_lease_ttl_seconds: float = 20.0
    # Max time an acked (running) job may go without a result before the
    # Hub-side waiter gives up and marks it `timeout` rather than blocking forever.
    runtime_job_timeout_seconds: float = 60.0
    # Long-poll bounds for GET /runtime/agents/jobs/lease.
    runtime_poll_wait_default_seconds: float = 5.0
    runtime_poll_wait_max_seconds: float = 25.0
    # Server-side sleep granularity inside a long-poll/wait loop.
    runtime_poll_interval_seconds: float = 0.1
    # An agent with no heartbeat within this window is considered offline.
    runtime_agent_heartbeat_stale_seconds: float = 90.0

    # --- MCP package submission (docs/mcp/PACKAGE_SUBMISSION.md) ---
    mcp_packages_dir: Path = REPO_ROOT / "backend" / "mcp_packages"
    mcp_validation_timeout_seconds: float = 8.0  # spawn + tools/list + optional smoke call, during submit/revalidate
    mcp_max_source_chars: int = 200_000           # reject pathologically large single-file submissions
    # Base URL a spawned package uses to call the Hub's read-only /data API
    # (passed as WATI_HUB_URL env — docs/mcp/TOOL_CONTRACT.md). Change when the
    # API binds elsewhere or packages run on a Local Runtime Agent.
    hub_public_url: str = "http://127.0.0.1:8000"

    # --- operations: alert thresholds (GET /metrics/alerts, scripts/check_alerts.py) ---
    alert_fallback_rate_pct: float = 10.0        # % of LLM-path turns that fell back to rules
    alert_error_rate_pct: float = 5.0            # % of turns with an error Run
    alert_p95_latency_ms: float = 120_000.0      # per-turn wall time
    alert_daily_token_budget: int = 2_000_000    # input+output tokens per day
    alert_satisfaction_min_pct: float = 70.0     # weekly 👍/(👍+👎), only when n >= alert_min_ratings
    alert_min_ratings: int = 10
    alert_accuracy_min_pct: float = 70.0         # latest regression-eval accuracy
    alert_webhook_url: str | None = None         # Slack/Teams incoming-webhook style: POST {"text": ...}

    # --- LLM wiki retrieval ---
    # Hybrid mix: BM25 keyword score * w + TF-IDF cosine * (1 - w), each
    # max-normalized per query. Weighted toward keyword because fab questions
    # key on exact identifiers (E-2003, Bin7, CONT_RES, LOT-xxxx).
    rag_keyword_weight: float = 0.6
    # Minimum wiki `confidence` the QA path will answer from; None = no filter.
    rag_min_confidence: str | None = None

    # --- knowledge ops ---
    rag_low_similarity: float = 0.08             # char-ngram cosine below this = probable knowledge gap
    knowledge_stale_days: int = 180              # doc not revised for this long = review candidate
    knowledge_unused_days: int = 30              # doc never retrieved in this window = candidate to prune/merge


@lru_cache
def get_settings() -> Settings:
    return Settings()
