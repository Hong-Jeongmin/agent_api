"""SSE variant of POST /threads/{id}/messages — streams each Tool/Skill/LLM
Run as an event while the turn executes, instead of blocking until the whole
turn (which can be 8+ steps) finishes. This is what backs the Chat screen's
"inline tool execution card" UX (design doc 7.1).

Implementation note: graph execution is synchronous (LangGraph nodes are
plain functions), so it runs on a background thread. The event loop
concurrently polls the Run table — a separate DB session/connection, backed
by SQLite WAL mode (see core/db.py) — for rows belonging to this turn_id and
emits one SSE event per newly-committed Run. This gives real incremental
progress (each event reflects a Run actually persisted to the Hub DB), not a
simulated typing effect.
"""

from __future__ import annotations

import asyncio
import json
import threading
import uuid

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from sse_starlette.sse import EventSourceResponse

from backend.app.api.routes_runs import _run_dict
from backend.app.core.db import Run, Thread, get_session
from backend.app.orchestrator import service

router = APIRouter(prefix="/threads", tags=["threads"])

POLL_INTERVAL_SECONDS = 0.15


class SendMessageBody(BaseModel):
    message: str


@router.post("/{thread_id}/messages/stream")
async def send_message_stream(thread_id: str, body: SendMessageBody) -> EventSourceResponse:
    check_session = get_session()
    try:
        if check_session.get(Thread, thread_id) is None:
            raise HTTPException(404, "Thread not found")
    finally:
        check_session.close()

    turn_id = uuid.uuid4().hex[:10]

    async def event_generator():
        done_event = threading.Event()
        result_holder: dict = {}

        def worker() -> None:
            worker_session = get_session()
            try:
                result_holder["result"] = service.start_turn(worker_session, thread_id, body.message, turn_id=turn_id)
            except Exception as exc:  # noqa: BLE001 - surfaced to the client as an SSE error event
                result_holder["error"] = str(exc)
            finally:
                worker_session.close()
                done_event.set()

        threading.Thread(target=worker, daemon=True).start()

        poll_session = get_session()
        sent_count = 0
        try:
            while True:
                poll_session.rollback()  # drop the read snapshot so committed writes become visible
                runs = (
                    poll_session.query(Run)
                    .filter(Run.turn_id == turn_id)
                    .order_by(Run.step_index)
                    .all()
                )
                for r in runs[sent_count:]:
                    yield {"event": "run", "data": json.dumps(_run_dict(r), ensure_ascii=False)}
                sent_count = len(runs)

                if done_event.is_set():
                    break
                await asyncio.sleep(POLL_INTERVAL_SECONDS)

            if "error" in result_holder:
                yield {"event": "error", "data": json.dumps({"message": result_holder["error"]}, ensure_ascii=False)}
            else:
                yield {"event": "final", "data": json.dumps(result_holder["result"], ensure_ascii=False)}
        finally:
            poll_session.close()

    return EventSourceResponse(event_generator())
