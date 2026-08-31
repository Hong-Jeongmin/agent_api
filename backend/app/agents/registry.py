"""Design doc 5.2 하위 에이전트 + 7.4 Agent 화면. Anomaly Watch Agent is
explicitly out of scope for this phase (design doc marks it "확장"/P4)."""

from __future__ import annotations

from dataclasses import dataclass, field

from backend.app.tools.base import TOOL_REGISTRY


@dataclass
class AgentDef:
    id: str
    name: str
    description: str
    tool_names: list[str] = field(default_factory=list)

    def location_breakdown(self) -> dict[str, int]:
        counts = {"LOCAL": 0, "HUB": 0, "REMOTE": 0}
        for t in self.tool_names:
            spec = TOOL_REGISTRY.get(t)
            if spec:
                counts[spec.location] += 1
        return counts


AGENTS: list[AgentDef] = [
    # The core agent *is* the domain-knowledge chatbot (user requirement 1:
    # "도메인 지식기반 검색 챗봇(core agent로 활용)"): it routes every request
    # (LangGraph planner/synthesize) and answers knowledge questions itself.
    # Previously split into "Orchestrator" + "Domain Knowledge" agents, but no
    # separate reasoning ever happened in the second one — merged.
    AgentDef(
        id="orchestrator",
        name="Core Agent (Domain Knowledge Chatbot)",
        description="자연어 요청 해석/라우팅 + Test Spec·Bin 정의·장비 매뉴얼·전산 에러 조치·과거 이슈·Test Item Ontology 지식 검색 Q&A",
        tool_names=["knowledge.search", "ontology.lookup", "case_history.search"],
    ),
    AgentDef(
        id="test_data_analysis",
        name="Test Data Analysis Agent",
        description="STDF/DB 기반 수율·Bin·Parametric·Trend 분석, Ontology 기반 유사불량 분석",
        tool_names=[
            "yield_db.query", "stdf.parse", "python.run", "wafermap.render", "chart.scatter",
            "pattern.classify", "tester.fetch", "file.read", "file.write", "ontology.lookup",
            "lot_history.query", "data.export_table", "data.import_table",
            "yield_db.list_lots_by_date", "stdf.find_chip",
        ],
    ),
    AgentDef(
        id="smart_report",
        name="Smart Report Agent",
        description="분석 아티팩트를 근거로 리포트(요약/원인/조치 제안) 생성",
        tool_names=["report.export", "knowledge.search", "file.write"],
    ),
]

AGENTS_BY_ID = {a.id: a for a in AGENTS}
