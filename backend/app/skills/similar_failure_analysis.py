"""similar-failure-analysis skill: 불량 chip 분석 시 Test Item Ontology를
활용해 "이 test item이 어떤 fail mode를 screen하는지" + "관련된 과거 유사
사례"를 함께 정리한다. 유사 사례는 두 출처에서 온다 — 정적 RAG 위키(knowledge.search)와
실제 과거 분석 이력 DB(case_history.search, backend/app/core/db.py::AnalysisCase).
Tool 여러 개의 결과를 조합하는 복합 워크플로우이므로 설계서 6장 분류상 Skill이다."""

from __future__ import annotations

from backend.app.skills.base import SkillResult


def compute(
    *, test_name: str, ontology: dict, knowledge_hits: list, case_history_hits: list[dict] | None = None,
) -> SkillResult:
    related_bins = ontology.get("related_bins", [])
    wiki_cases = [
        {"source_type": "wiki", "source": h.source, "category": h.category, "excerpt": h.text[:300]}
        for h in knowledge_hits
    ]
    db_cases = [
        {
            "source_type": "case_db",
            "source": f"Lot {h['lot_id']} ({h['created_at'][:10]})",
            "category": h.get("pattern", ""),
            "excerpt": h.get("root_cause_summary", "")[:300],
        }
        for h in (case_history_hits or [])
    ]
    similar_cases = db_cases + wiki_cases

    bin_desc = ", ".join(f"Bin {b['bin_no']}({b['bin_name']})" for b in related_bins) or "연관 Bin 없음"
    summary = (
        f"{test_name} ({ontology.get('category_major')}/{ontology.get('category_minor')}) — "
        f"연관 Fail Mode: {bin_desc} · 과거 분석 이력 {len(db_cases)}건 · 참고 문서 {len(wiki_cases)}건"
    )

    return SkillResult(
        summary=summary,
        data={
            "test_name": test_name,
            "category_major": ontology.get("category_major"),
            "category_minor": ontology.get("category_minor"),
            "definition": ontology.get("definition"),
            "mechanism": ontology.get("mechanism"),
            "related_bins": related_bins,
            "similar_cases": similar_cases,
        },
        artifact_name=f"similar_failure_{test_name}",
        preview=similar_cases,
    )
