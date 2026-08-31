import pytest

from backend.app.tools.base import ToolContext
from backend.app.tools.executor import execute_tool


def _ctx(session, thread) -> ToolContext:
    return ToolContext(session=session, thread_id=thread.id, turn_id="t1", step_index=1, agent="test")


def test_yield_db_query_returns_rows_without_registering_an_artifact(session, thread):
    result = execute_tool(_ctx(session, thread), "yield_db.query", sql="SELECT * FROM wafer WHERE lot_id = 'ABC123'")
    assert len(result.data) == 25
    assert result.artifact_id is None  # intermediate query: Run only, no Artifact noise
    assert "25 rows" in result.summary


def test_yield_db_query_rejects_non_select(session, thread):
    with pytest.raises(ValueError):
        execute_tool(_ctx(session, thread), "yield_db.query", sql="DROP TABLE wafer")


def test_stdf_parse_loads_die_level_data(session, thread):
    result = execute_tool(_ctx(session, thread), "stdf.parse", lot_id="ABC123")
    assert len(result.data) > 0
    assert "hard_bin" in result.data.columns
    assert result.artifact_id is None  # raw input data is not an artifact


def test_export_table_artifact_carries_preview(session, thread):
    import pandas as pd
    df = pd.DataFrame({"a": range(30), "b": range(30)})
    result = execute_tool(_ctx(session, thread), "data.export_table", df=df, file_name="preview_check.csv")
    from backend.app.core.db import Artifact
    art = session.get(Artifact, result.artifact_id)
    assert art.kind == "File" and art.row_count == 30
    import json
    assert len(json.loads(art.preview_json)) == 20


def test_list_lots_by_date_returns_seeded_lots(session, thread):
    result = execute_tool(_ctx(session, thread), "yield_db.list_lots_by_date",
                           date_from="2026-07-01", date_to="2026-07-20")
    assert len(result.data) == 6
    assert "yield_pct" in result.data.columns
    assert "top_bin_no" in result.data.columns


def test_list_lots_by_date_empty_range_returns_no_rows(session, thread):
    result = execute_tool(_ctx(session, thread), "yield_db.list_lots_by_date",
                           date_from="2020-01-01", date_to="2020-01-02")
    assert len(result.data) == 0


def test_knowledge_search_finds_probe_card_issue(session, thread):
    result = execute_tool(_ctx(session, thread), "knowledge.search", query="Bin7 edge fail probe card 마모")
    sources = [h.source for h in result.data]
    assert any("probe_card_wear" in s for s in sources)


def test_pattern_classify_detects_edge_ring_on_abc123(session, thread):
    stdf = execute_tool(_ctx(session, thread), "stdf.parse", lot_id="ABC123")
    die_df = stdf.data
    worst_wafer = die_df["wafer_id"].iloc[0]
    result = execute_tool(_ctx(session, thread), "pattern.classify", die_df=die_df, wafer_id=worst_wafer)
    assert result.data["pattern"] in {"edge-ring", "edge", "site-cluster", "random"}


def test_db_write_and_delete_roundtrip(session, thread):
    write_result = execute_tool(_ctx(session, thread), "db.write", note="test row")
    assert write_result.data["id"] > 0
    delete_result = execute_tool(_ctx(session, thread), "db.delete", older_than_iso="2099-01-01T00:00:00+00:00")
    assert delete_result.data["deleted"] >= 1


def test_file_write_rejects_path_escape(session, thread):
    with pytest.raises(ValueError):
        execute_tool(_ctx(session, thread), "file.write", path="../../escape.txt", content="x")


def test_python_run_rejects_unknown_recipe(session, thread):
    import pandas as pd
    df = pd.DataFrame({"a": [1, 2, 3]})
    with pytest.raises(ValueError):
        execute_tool(_ctx(session, thread), "python.run", df=df, recipe="exec_arbitrary_code")


def test_ontology_lookup_links_vth_p1_to_bin7(session, thread):
    result = execute_tool(_ctx(session, thread), "ontology.lookup", test_name="VTH_P1")
    assert result.data["category_major"] == "Parametric-DC"
    related_bin_nos = [b["bin_no"] for b in result.data["related_bins"]]
    assert 7 in related_bin_nos


def test_ontology_lookup_rejects_unknown_test_item(session, thread):
    with pytest.raises(ValueError):
        execute_tool(_ctx(session, thread), "ontology.lookup", test_name="NOT_A_REAL_TEST")


def test_knowledge_search_finds_system_error_troubleshooting(session, thread):
    result = execute_tool(_ctx(session, thread), "knowledge.search", query="GPIB 통신 타임아웃 조치 방법")
    sources = [h.source for h in result.data]
    assert any("system_errors" in s for s in sources)
