from backend.app.skills import (
    bin_pareto,
    parametric_analysis,
    similar_failure_analysis,
    site_correlation,
    tester_correlation,
    wafermap_analysis,
    yield_analysis,
)
from backend.app.tools.base import ToolContext
from backend.app.tools.executor import execute_tool


def _ctx(session, thread) -> ToolContext:
    return ToolContext(session=session, thread_id=thread.id, turn_id="t1", step_index=1, agent="test")


def _load_abc123(session, thread):
    wafer_df = execute_tool(_ctx(session, thread), "yield_db.query", sql="SELECT * FROM wafer WHERE lot_id = 'ABC123'").data
    bin_df = execute_tool(_ctx(session, thread), "yield_db.query", sql="SELECT * FROM bin_summary WHERE lot_id = 'ABC123'").data
    die_df = execute_tool(_ctx(session, thread), "stdf.parse", lot_id="ABC123").data
    return wafer_df, bin_df, die_df


def test_yield_analysis_flags_abc123_as_anomalous(session, thread):
    wafer_df, _, _ = _load_abc123(session, thread)
    result = yield_analysis.compute(wafer_df)
    assert result.data["lot_yield_pct"] < 90


def test_bin_pareto_top_bin_is_bin7(session, thread):
    _, bin_df, _ = _load_abc123(session, thread)
    result = bin_pareto.compute(bin_df)
    assert result.data["top_bin_no"] == 7
    assert result.data["top_bin_pct"] > 40


def test_site_correlation_flags_site_3_or_4(session, thread):
    _, _, die_df = _load_abc123(session, thread)
    result = site_correlation.compute(die_df, focus_bin_no=7)
    table = result.data["site_table"]
    top_site_row = table.sort_values("bin7_share_pct", ascending=False).iloc[0]
    assert int(top_site_row["site"]) in (3, 4)


def test_wafermap_analysis_finds_high_edge_ratio_wafer(session, thread):
    _, _, die_df = _load_abc123(session, thread)
    result = wafermap_analysis.compute(die_df)
    assert result.data["stats_table"]["edge_ratio"].max() > 0.3


def test_parametric_analysis_flags_marginal_test_items(session, thread):
    _, _, die_df = _load_abc123(session, thread)
    result = parametric_analysis.compute(die_df)
    assert (result.data["cpk_table"]["marginal"]).any()


def test_tester_correlation_flags_worst_tester(session, thread):
    _, _, die_df = _load_abc123(session, thread)
    result = tester_correlation.compute(die_df, focus_test_name="VTH_P1")
    table = result.data["tester_table"]
    assert set(table["tester_id"]) == {"TESTER-01", "TESTER-02", "TESTER-03", "TESTER-04"}
    assert table["total_die"].sum() == len(die_df)
    assert "VTH_P1_mean" in table.columns
    worst = table.sort_values("fail_rate_pct", ascending=False).iloc[0]
    assert worst["tester_id"] in table["tester_id"].values


def test_similar_failure_analysis_links_bin7_to_probe_card_issues(session, thread):
    ontology_result = execute_tool(_ctx(session, thread), "ontology.lookup", test_name="VTH_P1")
    knowledge_result = execute_tool(_ctx(session, thread), "knowledge.search",
                                     query="Bin 7 Param High Edge edge fail 원인 probe card 사례")

    result = similar_failure_analysis.compute(
        test_name="VTH_P1", ontology=ontology_result.data, knowledge_hits=knowledge_result.data,
    )
    related_bin_nos = [b["bin_no"] for b in result.data["related_bins"]]
    assert 7 in related_bin_nos
    sources = [c["source"] for c in result.data["similar_cases"]]
    assert any("probe_card_wear" in s for s in sources)
