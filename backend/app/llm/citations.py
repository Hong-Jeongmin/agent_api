"""Turns retrieved wiki chunks into what the user and the model actually see.

The wiki labels every doc with `source_status` (where the claim came from) and
`confidence` (how far to lean on it). Carrying those into the answer is the
whole point of the contract: "probe card 마모가 원인" read off a closed 8D case
that verified its own fix is a different claim from the same sentence read off
a partial report, and an answer that prints both as bare filenames hides the
difference the wiki went to the trouble of recording.
"""

from __future__ import annotations

from backend.app.wiki.schema import CONFIDENCE_KO, SOURCE_STATUS_KO


def excerpt_from_hit(hit, chars: int = 300) -> dict:
    """KnowledgeHit -> the excerpt dict carried through GraphState."""
    return {
        "source": hit.source,
        "title": hit.title or hit.source,
        "excerpt": hit.text[:chars],
        "doc_type": hit.doc_type,
        "confidence": hit.confidence,
        "source_status": hit.source_status,
    }


def _label(excerpt: dict) -> str:
    parts = []
    status = SOURCE_STATUS_KO.get(excerpt.get("source_status", ""))
    if status:
        parts.append(status)
    conf = CONFIDENCE_KO.get(excerpt.get("confidence", ""))
    if conf:
        parts.append(f"신뢰도 {conf}")
    return " · ".join(parts)


def format_citation(excerpt: dict) -> str:
    title = excerpt.get("title") or excerpt.get("source", "")
    source = excerpt.get("source", "")
    line = f"  - {title}" if title == source else f"  - {title} (`{source}`)"
    label = _label(excerpt)
    return f"{line} — {label}" if label else line


def format_sources_section(excerpts: list[dict], limit: int = 4) -> str | None:
    if not excerpts:
        return None
    lines = [format_citation(e) for e in excerpts[:limit]]
    return "**참고 문서**:\n" + "\n".join(lines)


def render_knowledge_for_prompt(excerpts: list[dict], limit: int = 6) -> str:
    """The knowledge block handed to the model. Each doc is introduced by its
    status/confidence so the model can hedge a low-confidence source instead of
    stating everything with equal certainty."""
    if not excerpts:
        return "(검색된 지식 문서 없음)"
    blocks = []
    for e in excerpts[:limit]:
        label = _label(e) or "라벨 없음"
        blocks.append(f"[{e.get('source', '')}] {e.get('title', '')} — {label}\n{e.get('excerpt', '')}")
    return "\n\n".join(blocks)


KNOWLEDGE_PROMPT_RULES = (
    "지식 문서는 각각 출처 상태와 신뢰도가 표시되어 있습니다. "
    "'신뢰도 높음'·'공식 문서'는 단정적으로 인용해도 되지만, '신뢰도 중간/낮음' 또는 '정리·해석' 문서는 "
    "\"~로 관찰된 사례가 있습니다\"처럼 한정해서 서술하고, 근거가 부족하면 부족하다고 밝히세요. "
    "문서에 없는 내용을 지어내지 마세요."
)
