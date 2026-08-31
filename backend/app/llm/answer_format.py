"""Formats the structured finish_analysis result of the agentic loop into the
chat answer. The conclusion text is LLM-authored (grounded in tool results it
saw); hypotheses/actions are rendered as sections so the answer reads like a
root-cause report rather than a paragraph."""

from __future__ import annotations

from backend.app.llm.citations import format_sources_section

_CONF_KO = {"high": "높음", "medium": "중간", "low": "낮음"}


def build_agentic_answer(agentic: dict, knowledge_excerpts: list[dict]) -> str:
    c = agentic.get("conclusion") or {}
    parts = [c.get("conclusion", "").strip()]

    hyps = c.get("root_cause_hypotheses") or []
    if hyps:
        lines = [f"{i}. **{h.get('hypothesis', '')}** (신뢰도 {_CONF_KO.get(h.get('confidence'), h.get('confidence', ''))})\n   근거: {h.get('evidence', '')}"
                 for i, h in enumerate(hyps, 1)]
        parts.append("**원인 가설**:\n" + "\n".join(lines))

    actions = c.get("recommended_actions") or []
    if actions:
        parts.append("**권고 조치**:\n" + "\n".join(f"- {a}" for a in actions))

    sources = format_sources_section(knowledge_excerpts, limit=4)
    if sources:
        parts.append(sources)

    steps = agentic.get("steps")
    calls = agentic.get("tool_calls") or []
    parts.append(f"_(에이전트가 {steps} step 동안 tool {len(calls)}개를 선택 실행 — "
                 f"종합 신뢰도 {_CONF_KO.get(c.get('confidence'), c.get('confidence', ''))})_")
    return "\n\n".join(p for p in parts if p)
