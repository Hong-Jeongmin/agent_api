from __future__ import annotations

from typing import Iterator

from fastapi import HTTPException
from sqlalchemy.orm import Session

from backend.app.core.db import Thread, get_session


def get_db() -> Iterator[Session]:
    session = get_session()
    try:
        yield session
    finally:
        session.close()


class StepCounter:
    """Minimal per-request step counter for direct (non-chat-graph) REST
    endpoints — the LangGraph nodes use GraphState.step_counter for the same
    purpose (see orchestrator/state.py next_step()), but there is no
    GraphState here since these routers never go through the chat graph."""

    def __init__(self) -> None:
        self._n = 0

    def next(self) -> int:
        self._n += 1
        return self._n


def get_or_create_thread(db: Session, thread_id: str | None, title: str) -> Thread:
    if thread_id:
        thread = db.get(Thread, thread_id)
        if thread is None:
            raise HTTPException(404, "Thread not found")
        return thread
    thread = Thread(title=title)
    db.add(thread)
    db.commit()
    return thread
