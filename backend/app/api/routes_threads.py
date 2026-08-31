from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import desc
from sqlalchemy.orm import Session

from backend.app.api.deps import get_db
from backend.app.core.db import Message, Thread
from backend.app.orchestrator import service

router = APIRouter(prefix="/threads", tags=["threads"])


class CreateThreadBody(BaseModel):
    title: str = "New Session"


class SendMessageBody(BaseModel):
    message: str


def _thread_dict(t: Thread) -> dict:
    return {"id": t.id, "title": t.title, "created_at": t.created_at.isoformat()}


def _message_dict(m: Message) -> dict:
    return {"id": m.id, "role": m.role, "content": m.content, "created_at": m.created_at.isoformat()}


@router.post("")
def create_thread(body: CreateThreadBody, db: Session = Depends(get_db)) -> dict:
    thread = Thread(title=body.title)
    db.add(thread)
    db.commit()
    return _thread_dict(thread)


@router.get("")
def list_threads(db: Session = Depends(get_db)) -> list[dict]:
    threads = db.query(Thread).order_by(desc(Thread.created_at)).all()
    return [_thread_dict(t) for t in threads]


@router.get("/{thread_id}")
def get_thread(thread_id: str, db: Session = Depends(get_db)) -> dict:
    thread = db.get(Thread, thread_id)
    if thread is None:
        raise HTTPException(404, "Thread not found")
    return _thread_dict(thread)


@router.get("/{thread_id}/messages")
def list_messages(thread_id: str, db: Session = Depends(get_db)) -> list[dict]:
    messages = db.query(Message).filter(Message.thread_id == thread_id).order_by(Message.created_at).all()
    return [_message_dict(m) for m in messages]


@router.post("/{thread_id}/messages")
def send_message(thread_id: str, body: SendMessageBody, db: Session = Depends(get_db)) -> dict:
    thread = db.get(Thread, thread_id)
    if thread is None:
        raise HTTPException(404, "Thread not found")
    return service.start_turn(db, thread_id, body.message)
