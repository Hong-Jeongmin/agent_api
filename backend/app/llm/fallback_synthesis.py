"""Deterministic, human-readable answer builder used when running without an
ANTHROPIC_API_KEY (FakeLLMClient). Previously the offline path just echoed
FakeLLMClient's generic placeholder — which dumped the raw prompt text
(including the Python dict repr of `findings`) straight into the chat
bubble. This instead formats the same structured findings/knowledge the real
LLM would have been given into clean Korean sections, so the demo is
legible even with no API key configured."""

from __future__ import annotations

from backend.app.llm.citations import format_citation, format_sources_section


def _yield_section(findings: dict) -> str | None:
    y = findings.get("yield")
    if not y:
        return None
    anomalous = y.get("anomalous_wafers") or []
    detail = f"({len(anomalous)}개 웨이퍼가 이상 범위)" if anomalous else "(이상 웨이퍼 없음)"
    return f"**수율 현황**: Lot 전체 수율 {y.get('lot_yield_pct')}% {detail}"


def _bin_section(findings: dict) -> str | None:
    b = findings.get("bin_pareto")
    if not b:
        return None
    return f"**주요 불량 Bin**: Bin {b.get('top_bin_no')}이 전체 불량의 {b.get('top_bin_pct')}%를 차지"


def _outlier_section(findings: dict) -> str | None:
    o = findings.get("outlier")
    if not o:
        return None
    return f"**Outlier(Parametric Cpk) 분석**: {o.get('summary', '')}"


def _trend_section(findings: dict) -> str | None:
    t = findings.get("trend")
    if not t:
        return None
    return f"**Trend(Lot 간 추이) 분석**: {t.get('summary', '')}"


def _spatial_section(findings: dict) -> str | None:
    s = findings.get("spatial")
    if not s:
        return None
    pattern = (s.get("pattern") or {}).get("pattern")
    return f"**Wafer Map 패턴**: {s.get('worst_wafer_id')}에서 '{pattern}' 패턴 확인"


def _site_section(findings: dict) -> str | None:
    s = findings.get("site_correlation")
    if not s or not s.get("summary"):
        return None
    return f"**Site 상관관계**: {s['summary']}"


def _similar_failure_section(findings: dict) -> str | None:
    sf = findings.get("similar_failure")
    if not sf:
        return None
    related = sf.get("related_bins") or []
    related_txt = ", ".join(f"Bin {b['bin_no']}({b['bin_name']})" for b in related) or "없음"
    lines = [
        f"**연관 Test Item**: {sf.get('test_name')} ({sf.get('category_major')}/{sf.get('category_minor')}) "
        f"— 연관 Fail Mode: {related_txt}"
    ]
    cases = sf.get("similar_cases") or []
    if cases:
        case_lines = "\n".join(f"  - {c['source']}: {c['excerpt'][:120]}" for c in cases[:2])
        lines.append(f"**유사 과거 사례**:\n{case_lines}")
    return "\n".join(lines)


def _knowledge_section(knowledge_excerpts: list[dict], limit: int = 3) -> str | None:
    return format_sources_section(knowledge_excerpts, limit=limit)


_OFFLINE_NOTE = (
    "_(ANTHROPIC_API_KEY 미설정 — 위 내용은 실행된 Tool/Skill 결과를 그대로 정리한 오프라인 요약입니다. "
    "실제 Claude API 연동 시 더 자연스러운 원인 해석과 조치 제안이 추가됩니다.)_"
)


def build_fallback_answer(findings: dict, knowledge_excerpts: list[dict]) -> str:
    if not findings:
        # Domain QA path — no analysis pipeline ran, only knowledge.search.
        if not knowledge_excerpts:
            return (
                "관련된 지식을 찾지 못했습니다. 질문을 조금 더 구체적으로 표현해 주시겠어요?\n\n" + _OFFLINE_NOTE
            )
        lines = ["위키에서 관련 문서를 찾았습니다:\n"]
        for e in knowledge_excerpts[:3]:
            lines.append(f"{format_citation(e).lstrip()}\n\n  {e['excerpt']}\n")
        lines.append(_OFFLINE_NOTE)
        return "\n".join(lines)

    sections = [
        _yield_section(findings),
        _bin_section(findings),
        _outlier_section(findings),
        _trend_section(findings),
        _spatial_section(findings),
        _site_section(findings),
        _similar_failure_section(findings),
        _knowledge_section(knowledge_excerpts),
    ]
    parts = [s for s in sections if s]
    parts.append(_OFFLINE_NOTE)
    return "\n\n".join(parts)
