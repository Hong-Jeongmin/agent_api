from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass
class SkillResult:
    summary: str
    data: Any = None
    artifact_name: str = ""
    preview: list[dict] = field(default_factory=list)
