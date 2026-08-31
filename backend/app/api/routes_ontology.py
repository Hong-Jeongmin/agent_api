"""Read-only Test Item Ontology browsing — for a future Domain Knowledge /
Agent screen, and handy for manual inspection independent of a chat turn."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException

from backend.app.tools.base import ToolContext
from backend.app.tools.ontology_tools import run as ontology_lookup
from simulation.generator.catalog import TEST_ITEMS

router = APIRouter(prefix="/ontology", tags=["ontology"])


@router.get("/test-items")
def list_test_items() -> list[dict]:
    return [
        {"test_no": t.test_no, "test_name": t.test_name, "category_major": t.category_major,
         "category_minor": t.category_minor, "unit": t.unit}
        for t in TEST_ITEMS
    ]


@router.get("/test-items/{test_name}")
def get_test_item(test_name: str) -> dict:
    # ontology.lookup only needs DB access, no session/thread bookkeeping — a
    # throwaway ToolContext with empty ids is fine for this read-only route.
    try:
        result = ontology_lookup(ToolContext(session=None, thread_id="", turn_id="", step_index=0), test_name=test_name)
    except ValueError as exc:
        raise HTTPException(404, str(exc))
    return result.data
