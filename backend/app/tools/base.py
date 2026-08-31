from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Callable

from sqlalchemy.orm import Session


@dataclass
class ToolContext:
    session: Session
    thread_id: str
    turn_id: str
    step_index: int
    agent: str = ""


@dataclass
class ToolResult:
    summary: str
    data: Any = None
    artifact_id: str | None = None
    extra: dict = field(default_factory=dict)


@dataclass
class ToolSpec:
    name: str
    location: str  # HUB | LOCAL | REMOTE
    approval: str  # always | conditional | auto
    description: str
    fn: Callable[..., ToolResult]


TOOL_REGISTRY: dict[str, ToolSpec] = {}


def tool(name: str, location: str, approval: str = "auto", description: str = ""):
    def deco(fn: Callable[..., ToolResult]) -> Callable[..., ToolResult]:
        TOOL_REGISTRY[name] = ToolSpec(name=name, location=location, approval=approval, description=description, fn=fn)
        return fn

    return deco
