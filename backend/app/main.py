import backend.app.core.bootstrap  # noqa: F401,E402  (must run before numpy/pandas import)

import logging

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from backend.app.api import (
    routes_agents,
    routes_artifacts,
    routes_chat_stream,
    routes_dashboard,
    routes_data,
    routes_evaluation,
    routes_feedback,
    routes_hitl,
    routes_knowledge,
    routes_knowledge_ops,
    routes_metrics,
    routes_ontology,
    routes_runs,
    routes_runtime,
    routes_threads,
    routes_tools,
)
from backend.app.core.config import get_settings
from backend.app.core.db import init_db

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("wafer_ai_orchestrator")

app = FastAPI(title="WATI — WT AI Orchestrator", version="0.1.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://localhost:3000"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(routes_threads.router)
app.include_router(routes_chat_stream.router)
app.include_router(routes_runs.router)
app.include_router(routes_artifacts.router)
app.include_router(routes_agents.router)
app.include_router(routes_hitl.router)
app.include_router(routes_runtime.router)
app.include_router(routes_dashboard.router)
app.include_router(routes_ontology.router)
app.include_router(routes_feedback.router)
app.include_router(routes_data.router)
app.include_router(routes_tools.router)
app.include_router(routes_metrics.router)
app.include_router(routes_evaluation.router)
app.include_router(routes_knowledge.router)
app.include_router(routes_knowledge_ops.router)


@app.exception_handler(ValueError)
async def value_error_handler(request: Request, exc: ValueError) -> JSONResponse:
    return JSONResponse(status_code=400, content={"detail": str(exc), "type": "ValueError"})


@app.exception_handler(FileNotFoundError)
async def file_not_found_handler(request: Request, exc: FileNotFoundError) -> JSONResponse:
    return JSONResponse(status_code=404, content={"detail": str(exc), "type": "FileNotFoundError"})


@app.exception_handler(Exception)
async def unhandled_exception_handler(request: Request, exc: Exception) -> JSONResponse:
    logger.exception("Unhandled error on %s %s", request.method, request.url.path)
    return JSONResponse(status_code=500, content={"detail": "Internal server error", "type": type(exc).__name__})


@app.on_event("startup")
def on_startup() -> None:
    init_db()
    settings = get_settings()
    if not settings.remote_db_path.exists():
        logger.warning(
            "Simulation data not found at %s — run `python -m simulation.generator.run_generate_all` first.",
            settings.remote_db_path,
        )
    if not (settings.rag_index_dir / "tfidf_store.pkl").exists():
        logger.warning(
            "RAG index not found — run `python -m backend.scripts.build_rag_index` first."
        )
    if not settings.anthropic_api_key:
        logger.warning("ANTHROPIC_API_KEY is not set — falling back to FakeLLMClient (canned responses).")


@app.get("/health")
def health() -> dict:
    return {"status": "ok"}
