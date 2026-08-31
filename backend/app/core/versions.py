"""Version stamps written onto every answer and evaluation run.

Bump PROMPT_VERSION whenever a system prompt, tool description, planner rule,
or chunking strategy changes — the weekly metrics are grouped by it, so a
quality shift can be attributed to *that* change rather than guessed at."""

from __future__ import annotations

from backend.app.core.config import get_settings

PROMPT_VERSION = "2026-08-28.2"  # .1 = agentic loop + LLM planner; .2 = whole-doc chunking for short wiki docs


def current_model() -> str:
    settings = get_settings()
    return settings.anthropic_model if settings.anthropic_api_key else "offline-rules"
