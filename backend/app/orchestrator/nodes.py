from __future__ import annotations

from typing import Any

import pandas as pd
from langchain_core.runnables import RunnableConfig
from langgraph.types import interrupt

from backend.app.core.config import get_settings
from backend.app.core.db import Message
from backend.app.core.tracking import record_case, track_run
from backend.app.hitl.policy import evaluate_always
from backend.app.llm.answer_format import build_agentic_answer
from backend.app.llm.citations import (
    KNOWLEDGE_PROMPT_RULES,
    excerpt_from_hit,
    render_knowledge_for_prompt,
)
from backend.app.llm.client import FakeLLMClient, get_llm_client
from backend.app.llm.fallback_synthesis import build_fallback_answer
from backend.app.orchestrator.agentic_analysis import run_agentic_analysis
from backend.app.orchestrator.analysis_toolbox import AnalysisToolbox
from backend.app.orchestrator.planner import plan
from backend.app.orchestrator.state import GraphState, next_step
from backend.app.rag.golden import lookup_verified_answer
from backend.app.skills import (
    bin_pareto,
    chip_inspection,
    lot_comparison,
    parametric_analysis,
    similar_failure_analysis,
    site_correlation,
    smart_report,
    tester_correlation,
    trend_analysis,
    wafermap_analysis,
    yield_analysis,
)
from backend.app.skills.executor import execute_skill
from backend.app.tools.base import ToolContext
from backend.app.tools.executor import execute_tool
from simulation.generator.catalog import BIN_BY_NO, BIN_SIGNATURE_TEST


def finish(state: GraphState, **updates: Any) -> dict:
    updates.setdefault("step_counter", state.get("step_counter", 0))
    return updates


def _clean_skill_data(result) -> dict:
    """Strip DataFrames out before a skill result goes into graph state — the
    checkpointer (MemorySaver) msgpack-serializes every state update, and a
    DataFrame isn't serializable. The full table already lives in the
    Artifact registered by execute_skill; only small summary fields need to
    survive in state for the LLM synthesis step."""
    data = result.data if isinstance(result.data, dict) else {}
    cleaned = {k: v for k, v in data.items() if not isinstance(v, pd.DataFrame)}
    return {"summary": result.summary, **cleaned}


def _ctx(config: RunnableConfig, state: GraphState, agent: str) -> ToolContext:
    cfg = config["configurable"]
    return ToolContext(
        session=cfg["session"], thread_id=state["thread_id"], turn_id=state["turn_id"],
        step_index=next_step(state), agent=agent,
    )


HISTORY_TURNS = 6


def _recent_history(session, thread_id: str, exclude_content: str) -> str:
    """Last few persisted messages of the thread (before the current user
    message) as plain text — conversational memory for the planner and the
    agentic loop, so follow-ups like '그 랏 리포트로 만들어줘' resolve."""
    rows = (session.query(Message).filter(Message.thread_id == thread_id)
            .order_by(Message.created_at.desc()).limit(HISTORY_TURNS + 1).all())
    rows = [m for m in rows if not (m.role == "user" and m.content == exclude_content)][:HISTORY_TURNS]
    return "\n".join(f"{'사용자' if m.role == 'user' else '에이전트'}: {m.content[:400]}" for m in reversed(rows))


def planner_node(state: GraphState, config: RunnableConfig) -> dict:
    session = config["configurable"]["session"]
    step = next_step(state)
    message = state["user_message"]
    history = _recent_history(session, state["thread_id"], message)
    llm = get_llm_client()
    with track_run(session, thread_id=state["thread_id"], turn_id=state["turn_id"], step_index=step,
                    kind="llm", name="Planner (LangGraph)", location="HUB", agent="orchestrator",
                    input_data={"message": message, "history_turns": history.count("\n") + 1 if history else 0}) as run:
        decision = plan(message, history, llm)
        if hasattr(llm, "parse"):
            run.record_llm_usage(llm)
        run.set_output_summary(
            f"intent={decision.intent}, lots={decision.lot_ids}, chip_id={decision.chip_id}, "
            f"dates={decision.date_from}~{decision.date_to} — {decision.rationale}"
        )
    date_range = (decision.date_from, decision.date_to) if decision.date_from and decision.date_to else None
    return finish(
        state,
        intent=decision.intent,
        lot_id=decision.lot_ids[0] if decision.lot_ids else None,
        lot_ids=decision.lot_ids, chip_id=decision.chip_id, date_range=date_range,
        history_text=history, findings={}, knowledge_excerpts=[],
        final_answer=(decision.clarification or "어느 LOT을 대상으로 할지 알려주세요.") if decision.intent == "clarify" else "",
    )


def route_intent(state: GraphState) -> str:
    return state["intent"]


def yield_analysis_node(state: GraphState, config: RunnableConfig) -> dict:
    """Test Data Analysis entry point. With a real LLM configured the agent
    chooses which analyses to run based on the lot overview (agentic loop);
    without one (tests / offline demo) the fixed pipeline runs. Both return the
    same findings/knowledge_excerpts shape and record an AnalysisCase."""
    llm = get_llm_client()
    if isinstance(llm, FakeLLMClient):
        return _fixed_yield_pipeline(state, config)
    try:
        return _agentic_yield_analysis(state, config, llm)
    except Exception as exc:  # noqa: BLE001 - API/network failure must not kill the turn
        session = config["configurable"]["session"]
        with track_run(session, thread_id=state["thread_id"], turn_id=state["turn_id"], step_index=next_step(state),
                        kind="llm", name="Agentic analysis fallback", location="HUB", agent="orchestrator",
                        input_data={"error": str(exc)[:300]}) as run:
            run.set_output_summary(f"agentic loop failed ({type(exc).__name__}) — falling back to fixed pipeline")
        return _fixed_yield_pipeline(state, config)


def _agentic_yield_analysis(state: GraphState, config: RunnableConfig, llm) -> dict:
    lot_id = state["lot_id"]
    session = config["configurable"]["session"]
    toolbox = AnalysisToolbox(lambda agent: _ctx(config, state, agent), lot_id, chip_id=state.get("chip_id"))
    outcome = run_agentic_analysis(
        llm=llm, toolbox=toolbox, session=session, thread_id=state["thread_id"], turn_id=state["turn_id"],
        next_step=lambda: next_step(state), user_message=state["user_message"],
        history=state.get("history_text", ""), max_steps=get_settings().agent_max_steps,
    )
    findings = dict(toolbox.findings)
    findings["agentic"] = {"conclusion": outcome.conclusion, "steps": outcome.steps, "tool_calls": outcome.tool_calls}

    record_case(
        session, thread_id=state["thread_id"], run_id="",
        lot_id=lot_id, top_bin_no=toolbox.top_bin_no or 0,
        bin_name=BIN_BY_NO[toolbox.top_bin_no].bin_name if toolbox.top_bin_no in BIN_BY_NO else "",
        signature_test_name=toolbox.signature_test,
        category_major=toolbox.category_major, category_minor=toolbox.category_minor,
        pattern=toolbox.pattern, yield_pct=toolbox.lot_yield_pct or 0.0,
        root_cause_summary=outcome.conclusion.get("conclusion", "")[:1000],
    )
    return finish(state, findings=findings, knowledge_excerpts=toolbox.knowledge_excerpts)


def _fixed_yield_pipeline(state: GraphState, config: RunnableConfig) -> dict:
    lot_id = state["lot_id"]

    yield_result = execute_tool(_ctx(config, state, "test_data_analysis"), "yield_db.query",
                                 sql=f"SELECT * FROM wafer WHERE lot_id = '{lot_id}'")
    wafer_df = yield_result.data

    bin_result = execute_tool(_ctx(config, state, "test_data_analysis"), "yield_db.query",
                               sql=f"SELECT * FROM bin_summary WHERE lot_id = '{lot_id}'")
    bin_df = bin_result.data

    stdf_result = execute_tool(_ctx(config, state, "test_data_analysis"), "stdf.parse", lot_id=lot_id)
    die_df = stdf_result.data

    yield_skill = execute_skill(_ctx(config, state, "test_data_analysis"), "yield-analysis", "LOCAL",
                                 yield_analysis.compute, wafer_df=wafer_df)
    pareto_skill = execute_skill(_ctx(config, state, "test_data_analysis"), "bin-pareto", "LOCAL",
                                  bin_pareto.compute, bin_df=bin_df)
    spatial_skill = execute_skill(_ctx(config, state, "test_data_analysis"), "wafermap-analysis", "LOCAL",
                                   wafermap_analysis.compute, die_df=die_df)

    worst_wafer = spatial_skill.data["worst_wafer_id"]
    wafermap_result = execute_tool(_ctx(config, state, "test_data_analysis"), "wafermap.render",
                                    die_df=die_df, wafer_id=worst_wafer)
    pattern_result = execute_tool(_ctx(config, state, "test_data_analysis"), "pattern.classify",
                                   die_df=die_df, wafer_id=worst_wafer)

    top_bin_no = pareto_skill.data["top_bin_no"]
    site_skill = execute_skill(_ctx(config, state, "test_data_analysis"), "site-correlation", "LOCAL",
                                site_correlation.compute, die_df=die_df, focus_bin_no=top_bin_no)

    outlier_skill = execute_skill(_ctx(config, state, "test_data_analysis"), "parametric-analysis", "LOCAL",
                                   parametric_analysis.compute, die_df=die_df)
    cpk_table = outlier_skill.data["cpk_table"]
    worst_test_name = str(cpk_table.iloc[0]["test_name"]) if not cpk_table.empty else None
    worst_is_marginal = bool(cpk_table.iloc[0]["marginal"]) if not cpk_table.empty else False
    scatter_path = None
    if worst_test_name and worst_is_marginal:
        scatter_result = execute_tool(_ctx(config, state, "test_data_analysis"), "chart.scatter",
                                       die_df=die_df, test_name=worst_test_name)
        scatter_path = scatter_result.data

    tester_skill = execute_skill(_ctx(config, state, "test_data_analysis"), "tester-correlation", "LOCAL",
                                  tester_correlation.compute, die_df=die_df, focus_test_name=worst_test_name)

    lot_meta_result = execute_tool(_ctx(config, state, "test_data_analysis"), "yield_db.query",
                                    sql=f"SELECT product FROM lot WHERE lot_id = '{lot_id}'")
    lot_product = lot_meta_result.data.iloc[0]["product"] if not lot_meta_result.data.empty else None
    trend_skill = None
    if lot_product:
        history_result = execute_tool(_ctx(config, state, "test_data_analysis"), "lot_history.query",
                                       product=lot_product, exclude_lot_id=lot_id, limit=5)
        trend_skill = execute_skill(
            _ctx(config, state, "test_data_analysis"), "trend-analysis", "LOCAL", trend_analysis.compute,
            current_lot_id=lot_id, current_yield_pct=yield_skill.data["lot_yield_pct"],
            current_top_bin_no=top_bin_no, history_df=history_result.data,
        )

    bin_name = BIN_BY_NO[top_bin_no].bin_name
    knowledge_result = execute_tool(_ctx(config, state, "orchestrator"), "knowledge.search",
                                     query=f"Bin {top_bin_no} {bin_name} edge fail 원인 probe card 사례")

    chip_skill = None
    chip_scatter_paths: list[str] = []
    if state.get("chip_id"):
        chip_skill = execute_skill(_ctx(config, state, "test_data_analysis"), "chip-inspection", "LOCAL",
                                   chip_inspection.compute, die_df=die_df, chip_id=state["chip_id"])
        for test_name in chip_skill.data.get("outlier_items", []):
            r = execute_tool(_ctx(config, state, "test_data_analysis"), "chart.chip_scatter",
                             die_df=die_df, chip_id=state["chip_id"], test_name=test_name)
            chip_scatter_paths.append(r.data["path"])

    findings = {
        "yield": _clean_skill_data(yield_skill),
        "bin_pareto": _clean_skill_data(pareto_skill),
        "spatial": {
            "worst_wafer_id": worst_wafer, "pattern": pattern_result.data, "summary": spatial_skill.summary,
            "chart_path": wafermap_result.data,
        },
        "site_correlation": _clean_skill_data(site_skill),
        "tester_correlation": _clean_skill_data(tester_skill),
        "outlier": {
            "summary": outlier_skill.summary,
            "worst_test_name": worst_test_name,
            "worst_cpk": float(cpk_table.iloc[0]["cpk"]) if not cpk_table.empty else None,
            "marginal_count": int(cpk_table["marginal"].sum()) if not cpk_table.empty else 0,
            "chart_path": scatter_path,
        },
    }
    if trend_skill is not None:
        findings["trend"] = _clean_skill_data(trend_skill)
    if chip_skill is not None:
        findings["chip"] = {**_clean_skill_data(chip_skill), "scatter_paths": chip_scatter_paths}
    knowledge_excerpts = (
        [excerpt_from_hit(h) for h in knowledge_result.data] if knowledge_result.data else []
    )

    signature_test = BIN_SIGNATURE_TEST.get(top_bin_no)
    category_major = category_minor = None
    if signature_test:
        ontology_result = execute_tool(_ctx(config, state, "orchestrator"), "ontology.lookup",
                                        test_name=signature_test)
        category_major = ontology_result.data.get("category_major")
        category_minor = ontology_result.data.get("category_minor")
        case_history_result = execute_tool(_ctx(config, state, "orchestrator"), "case_history.search",
                                            test_name=signature_test, bin_no=top_bin_no)
        similar_skill = execute_skill(
            _ctx(config, state, "test_data_analysis"), "similar-failure-analysis", "LOCAL",
            similar_failure_analysis.compute,
            test_name=signature_test, ontology=ontology_result.data, knowledge_hits=knowledge_result.data or [],
            case_history_hits=case_history_result.data or [],
        )
        findings["similar_failure"] = _clean_skill_data(similar_skill)

    record_case(
        config["configurable"]["session"], thread_id=state["thread_id"], run_id="",
        lot_id=lot_id, top_bin_no=top_bin_no, bin_name=bin_name, signature_test_name=signature_test,
        category_major=category_major, category_minor=category_minor,
        pattern=pattern_result.data.get("pattern") if isinstance(pattern_result.data, dict) else None,
        yield_pct=yield_skill.data["lot_yield_pct"],
        root_cause_summary=(findings.get("similar_failure") or {}).get("summary", outlier_skill.summary),
    )

    return finish(state, findings=findings, knowledge_excerpts=knowledge_excerpts)


def domain_qa_node(state: GraphState, config: RunnableConfig) -> dict:
    session = config["configurable"]["session"]
    # Expert-verified answers first: if an approved golden entry asks (nearly)
    # the same question, serve it verbatim instead of regenerating — this is
    # how a 👎 → corrected answer actually changes what users get. The
    # regression evaluator sets eval_mode to skip this and measure generation.
    verified = None
    if not state.get("eval_mode"):
        with track_run(session, thread_id=state["thread_id"], turn_id=state["turn_id"], step_index=next_step(state),
                        kind="tool", name="golden.lookup", location="HUB", agent="orchestrator",
                        input_data={"query": state["user_message"]}) as run:
            verified = lookup_verified_answer(session, state["user_message"])
            run.set_output_summary(
                f"verified answer matched (sim={verified['similarity']}) — entry {verified['entry_id']}" if verified
                else "no verified answer for this question"
            )
    if verified:
        answer = (f"{verified['answer']}\n\n"
                  f"_(도메인 전문가 검증 답변 · 검수자: {verified['reviewer'] or '미기재'} · "
                  f"유사 질문: \"{verified['question'][:60]}\")_")
        return finish(state, final_answer=answer, findings={}, knowledge_excerpts=[])

    result = execute_tool(_ctx(config, state, "orchestrator"), "knowledge.search", query=state["user_message"],
                          exclude_source_prefix="golden/" if state.get("eval_mode") else None)
    hits = result.data or []
    excerpts = [excerpt_from_hit(h, chars=400) for h in hits]
    return finish(state, knowledge_excerpts=excerpts, findings={})


def smart_report_node(state: GraphState, config: RunnableConfig) -> dict:
    lot_id = state.get("lot_id")
    if not lot_id:
        return finish(state, final_answer="리포트를 생성할 Lot ID를 찾지 못했습니다. 예: 'LOT ABC123 리포트 만들어줘'")

    partial = yield_analysis_node(state, config)
    findings = partial["findings"]
    knowledge_excerpts = partial["knowledge_excerpts"]

    session = config["configurable"]["session"]
    llm = get_llm_client()
    with track_run(session, thread_id=state["thread_id"], turn_id=state["turn_id"], step_index=next_step(state),
                    kind="llm", name="Smart Report 결론 생성", location="HUB", agent="smart_report",
                    input_data={"lot_id": lot_id}) as run:
        if findings.get("agentic"):
            # The agentic loop already produced an LLM-authored, tool-grounded conclusion.
            conclusion = build_agentic_answer(findings["agentic"], knowledge_excerpts)
        elif isinstance(llm, FakeLLMClient):
            conclusion = build_fallback_answer(findings, knowledge_excerpts)
        else:
            conclusion = llm.complete(
                system="당신은 반도체 Wafer Test 수율 분석 전문가입니다. 데이터 기반으로 간결한 원인 결론과 조치 제안을 작성하세요.",
                user=f"Lot {lot_id} 분석 결과: {findings}\n관련 과거 이슈: {knowledge_excerpts}",
            )
            run.record_llm_usage(llm)
        run.set_output_summary(conclusion[:200])

    outlier_finding = findings.get("outlier") or {}
    report_skill = smart_report.build_report_sections(
        lot_id=lot_id, yield_finding=findings["yield"], bin_pareto_finding=findings["bin_pareto"],
        site_finding=findings.get("site_correlation") or {}, knowledge_excerpts=knowledge_excerpts, conclusion_text=conclusion,
        outlier_finding=outlier_finding, trend_finding=findings.get("trend"),
        tester_finding=findings.get("tester_correlation"), chip_finding=findings.get("chip"),
        wafermap_image_path=findings.get("spatial", {}).get("chart_path"),
        scatter_image_path=outlier_finding.get("chart_path"),
        scatter_test_name=outlier_finding.get("worst_test_name"),
    )
    export_result = execute_tool(
        _ctx(config, state, "smart_report"), "report.export",
        title=report_skill.data["title"], sections=report_skill.data["sections"],
        file_name=f"{lot_id}_report.html", external=False, fmt="html",
    )

    return finish(
        state,
        findings={**findings, "report_path": export_result.data},
        knowledge_excerpts=knowledge_excerpts,
        final_answer=f"{lot_id} 리포트를 생성했습니다 ({export_result.summary}).\n\n{conclusion}",
    )


def chip_analysis_node(state: GraphState, config: RunnableConfig) -> dict:
    """req 5: 불량 chip id 하나만 입력해도 (수집 -> 분석 -> 리포트) 전체 flow가
    자동 실행되도록 하는 진입점. chip_id -> lot_id를 stdf.find_chip으로 해석한
    뒤 smart_report_node의 기존 체인(yield_analysis_node -> report.export)을
    그대로 재사용하고, 답변 맨 앞에 그 chip 자신의 실측 결과를 덧붙인다."""
    chip_id = state.get("chip_id")
    if not chip_id:
        return finish(state, final_answer="분석할 chip id를 찾지 못했습니다. 예: 'chip ABC123_W01_D-3_5 불량 분석하고 리포트 만들어줘'")

    find_result = execute_tool(_ctx(config, state, "test_data_analysis"), "stdf.find_chip", chip_id=chip_id)
    resolved_lot_id = find_result.data["lot_id"]
    die_row = find_result.data["die"]

    scoped_state: GraphState = {**state, "lot_id": resolved_lot_id}
    report = smart_report_node(scoped_state, config)

    chip = (report.get("findings") or {}).get("chip") or {}
    verdict = "PASS" if chip.get("is_pass", die_row.get("hard_bin") == 1) else f"FAIL — Bin {die_row.get('hard_bin')} ({die_row.get('bin_name')})"
    oos = ", ".join(chip.get("out_of_spec") or []) or "없음"
    chip_summary = (
        f"[Chip {chip_id}] {verdict} · Lot {resolved_lot_id} / wafer {die_row.get('wafer_id')} / site {die_row.get('site')} / "
        f"tester {die_row.get('tester_id')} / edge r={chip.get('edge_radius_frac', '?')} · spec 이탈 항목: {oos} · "
        f"인접 die 불량 {chip.get('neighbor_fail_count', '?')}/{chip.get('neighbor_count', '?')} · "
        f"같은 site 불량률 {chip.get('same_site_fail_pct', '?')}%\n\n"
    )
    return finish(
        state,
        lot_id=resolved_lot_id,
        findings=report.get("findings", {}),
        knowledge_excerpts=report.get("knowledge_excerpts", []),
        final_answer=chip_summary + report.get("final_answer", ""),
        step_counter=scoped_state.get("step_counter", state.get("step_counter", 0)),
    )


def data_gathering_node(state: GraphState, config: RunnableConfig) -> dict:
    """Test Data Gathering: either one lot's die-level data -> CSV export, or
    a date-range lot listing. No LLM — the Table/File artifacts registered by
    the tools are the deliverable, surfaced inline in chat via
    service._handle_result's `artifacts`."""
    lot_id = state.get("lot_id")
    date_range = state.get("date_range")
    if lot_id:
        stdf_result = execute_tool(_ctx(config, state, "test_data_analysis"), "stdf.parse", lot_id=lot_id)
        die_df = stdf_result.data
        export_result = execute_tool(_ctx(config, state, "test_data_analysis"), "data.export_table",
                                     df=die_df, file_name=f"{lot_id}_die_data.csv")
        answer = (f"LOT {lot_id} die-level 데이터 {len(die_df):,}행 × {len(die_df.columns)}열 수집 완료 — "
                  f"아래 CSV({export_result.summary})를 내려받을 수 있습니다.")
        return finish(state, final_answer=answer)
    if date_range:
        date_from, date_to = date_range
        result = execute_tool(_ctx(config, state, "test_data_analysis"), "yield_db.list_lots_by_date",
                              date_from=date_from, date_to=date_to)
        return finish(state, final_answer=f"{date_from} ~ {date_to} 기간 Lot {len(result.data)}건 조회 완료.")
    return finish(state, final_answer="수집할 LOT ID 또는 날짜 범위(YYYY-MM-DD ~ YYYY-MM-DD)를 찾지 못했습니다.")


def lot_comparison_node(state: GraphState, config: RunnableConfig) -> dict:
    lot_ids = state.get("lot_ids") or []
    if len(lot_ids) < 2:
        return finish(state, final_answer="비교할 LOT ID 2개가 필요합니다. 예: 'LOT ABC123 vs LOT LOT-9F21 비교해줘'")
    lot_a, lot_b = lot_ids[0], lot_ids[1]

    def _lot_bin_df(lot_id: str):
        bin_result = execute_tool(_ctx(config, state, "test_data_analysis"), "yield_db.query",
                                  sql=f"SELECT * FROM bin_summary WHERE lot_id = '{lot_id}'")
        wafer_result = execute_tool(_ctx(config, state, "test_data_analysis"), "yield_db.query",
                                    sql=f"SELECT * FROM wafer WHERE lot_id = '{lot_id}'")
        return bin_result.data, int(wafer_result.data["total_die"].sum())

    bin_a, total_a = _lot_bin_df(lot_a)
    bin_b, total_b = _lot_bin_df(lot_b)
    result = execute_skill(
        _ctx(config, state, "test_data_analysis"), "lot-comparison", "LOCAL", lot_comparison.compute,
        lot_a_id=lot_a, lot_a_bin_df=bin_a, lot_a_total_die=total_a,
        lot_b_id=lot_b, lot_b_bin_df=bin_b, lot_b_total_die=total_b,
    )
    return finish(state, final_answer=f"LOT {lot_a} vs {lot_b} Bin 비율 비교 완료.\n\n{result.summary}")


def db_action_node(state: GraphState, config: RunnableConfig) -> dict:
    step = next_step(state)
    decision = evaluate_always("db.delete")
    older_than = "2026-07-01T00:00:00+00:00"
    payload = {
        "tool": "db.delete",
        "location": "REMOTE (Yield DB · yms-prod-01)",
        "risk_level": decision.risk_level,
        "reason": decision.reason,
        "sql_preview": f"DELETE FROM temp_analysis WHERE created_at < '{older_than}';",
        "params": {"older_than_iso": older_than},
    }
    resume_value = interrupt(payload)
    if not resume_value or not resume_value.get("approved"):
        return finish(state, final_answer="요청하신 삭제 작업이 거부되어 실행하지 않았습니다.")

    session = config["configurable"]["session"]
    ctx = ToolContext(session=session, thread_id=state["thread_id"], turn_id=state["turn_id"],
                       step_index=step, agent="test_data_analysis")
    result = execute_tool(ctx, "db.delete", older_than_iso=older_than)
    return finish(state, final_answer=f"승인을 확인했습니다 — {result.summary}")


def synthesize_node(state: GraphState, config: RunnableConfig) -> dict:
    if state.get("final_answer"):
        return finish(state)

    findings = state.get("findings", {})
    if findings.get("agentic"):
        # The agentic loop's finish_analysis already is the LLM's synthesis —
        # no second model call, just formatting.
        return finish(state, final_answer=build_agentic_answer(findings["agentic"], state.get("knowledge_excerpts", [])))

    session = config["configurable"]["session"]
    step = next_step(state)
    llm = get_llm_client()
    with track_run(session, thread_id=state["thread_id"], turn_id=state["turn_id"], step_index=step,
                    kind="llm", name="LLM 종합 해석", location="HUB", agent=state.get("intent", ""),
                    input_data={"findings_keys": list(findings.keys())}) as run:
        if isinstance(llm, FakeLLMClient):
            answer = build_fallback_answer(findings, state.get("knowledge_excerpts", []))
        else:
            system = (
                "당신은 반도체 Wafer Test 데이터 분석 전문가입니다. 제공된 분석 결과와 지식 근거를 바탕으로 "
                "한국어로 간결하고 근거 있는 답변을 작성하세요. 수치는 반드시 제공된 데이터에서만 인용하고, "
                "출처가 있는 지식은 문서명을 함께 인용하세요. " + KNOWLEDGE_PROMPT_RULES
            )
            user = (
                f"사용자 질문: {state['user_message']}\n\n"
                f"분석 결과(findings): {findings}\n\n"
                f"관련 지식(knowledge wiki):\n{render_knowledge_for_prompt(state.get('knowledge_excerpts', []))}"
            )
            try:
                answer = llm.complete(system, user)
                run.record_llm_usage(llm)
            except Exception as exc:  # noqa: BLE001 - degrade to the deterministic summary, don't lose the turn
                answer = build_fallback_answer(findings, state.get("knowledge_excerpts", []))
                run.set_output_summary(f"LLM call failed ({type(exc).__name__}); offline summary used")
        run.set_output_summary(answer[:200])
    return finish(state, final_answer=answer)
