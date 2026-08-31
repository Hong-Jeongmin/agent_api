from __future__ import annotations

from fastapi import APIRouter, HTTPException

from backend.app.agents.registry import AGENTS, AGENTS_BY_ID
from backend.app.tools.base import TOOL_REGISTRY

router = APIRouter(prefix="/agents", tags=["agents"])


def _tool_dict(name: str) -> dict:
    spec = TOOL_REGISTRY[name]
    return {"name": spec.name, "location": spec.location, "approval": spec.approval, "description": spec.description}


@router.get("")
def list_agents() -> list[dict]:
    return [
        {
            "id": a.id, "name": a.name, "description": a.description,
            "location_breakdown": a.location_breakdown(),
            "tool_count": len(a.tool_names),
        }
        for a in AGENTS
    ]


@router.get("/{agent_id}")
def get_agent(agent_id: str) -> dict:
    agent = AGENTS_BY_ID.get(agent_id)
    if agent is None:
        raise HTTPException(404, "Agent not found")
    return {
        "id": agent.id, "name": agent.name, "description": agent.description,
        "location_breakdown": agent.location_breakdown(),
        "tools": [_tool_dict(t) for t in agent.tool_names],
    }
