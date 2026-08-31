"""Lookup data for the Tool 실행 page / Chat ToolComposer dropdowns. Tool
*execution* deliberately has no REST entry point here — every tool runs
through the chat turn (POST /threads/{id}/messages[/stream]) so that Run
cards, artifacts and history all land in one place."""

from __future__ import annotations

from fastapi import APIRouter

from backend.app.orchestrator.planner import known_lot_ids

router = APIRouter(prefix="/tools", tags=["tools"])


@router.get("/lot-ids")
def list_lot_ids() -> list[str]:
    return known_lot_ids()
