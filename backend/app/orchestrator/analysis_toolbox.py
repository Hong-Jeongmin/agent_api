"""LLM-facing analysis actions for the agentic analysis loop.

The registry tools (stdf.parse, wafermap.render, ...) take DataFrames and
return DataFrames — not something a model can pass around. This toolbox wraps
them as *actions* with scalar parameters bound to one lot: each action loads
the lot data (cached per turn), runs the existing Tool/Skill through
execute_tool/execute_skill (so Run + Artifact tracking is unchanged), and
returns a compact JSON-able summary the model can reason over. As a side
effect it accumulates `findings` in exactly the shape the fixed pipeline in
nodes.py produces, so smart_report / build_fallback_answer / record_case keep
working regardless of which path ran."""

from __future__ import annotations

import json
from typing import Any, Callable

import pandas as pd

from backend.app.skills import (
    bin_pareto,
    chip_inspection,
    lot_comparison,
    parametric_analysis,
    similar_failure_analysis,
    site_correlation,
    tester_correlation,
    trend_analysis,
    wafermap_analysis,
    yield_analysis,
)
from backend.app.skills.executor import execute_skill
from backend.app.tools.base import ToolContext
from backend.app.llm.citations import excerpt_from_hit
from backend.app.tools.executor import execute_tool
from simulation.generator.catalog import BIN_BY_NO, BIN_SIGNATURE_TEST

CtxFactory = Callable[[str], ToolContext]

_CONFIDENCE = {"type": "string", "enum": ["high", "medium", "low"]}


def _strict(name: str, description: str, properties: dict, required: list[str]) -> dict:
    return {
        "name": name,
        "description": description,
        "strict": True,
        "input_schema": {"type": "object", "properties": properties, "required": required, "additionalProperties": False},
    }


ANALYSIS_TOOLS: list[dict] = [
    _strict("wafer_spatial_stats",
            "Lot 내 모든 wafer의 불량 공간 분포 통계(edge_ratio, dominant site). 어떤 wafer가 이상을 주도하는지 찾을 때.",
            {}, []),
    _strict("render_wafer_map",
            "특정 wafer의 bin map 이미지를 그리고 불량 패턴(edge/edge-ring/site-cluster/random)을 분류. "
            "wafer_id는 wafer_spatial_stats 결과의 값 사용.",
            {"wafer_id": {"type": "string"}}, ["wafer_id"]),
    _strict("site_correlation",
            "probe site(1~4)별 fail rate 비교. focus_bin_no를 주면 그 Bin 불량의 site 편중도도 계산. "
            "장비성(probe card) 원인 가설 검증용.",
            {"focus_bin_no": {"type": ["integer", "null"]}}, ["focus_bin_no"]),
    _strict("tester_correlation",
            "tester(장비)별 fail rate 비교 + 특정 test item의 장비별 측정 drift. Lot 내 wafer가 여러 장비에 분산 측정되었을 때 장비 차이 검증용.",
            {"focus_test_name": {"type": ["string", "null"]}}, ["focus_test_name"]),
    _strict("parametric_cpk",
            "모든 test item의 Cpk 계산 — 어떤 측정 항목이 spec에 근접/이탈했는지(marginal) 식별.",
            {}, []),
    _strict("scatter_chart",
            "특정 test item의 die별 측정값 산점도(Pass/Fail, spec limit) 이미지 생성. parametric_cpk에서 marginal한 항목에 사용.",
            {"test_name": {"type": "string"}}, ["test_name"]),
    _strict("trend_vs_history",
            "동일 product의 과거 Lot 대비 이번 Lot 수율/최다불량 Bin 추이. 이번 Lot이 일회성인지 반복 이슈인지 판단.",
            {}, []),
    _strict("knowledge_search",
            "도메인 지식 RAG 검색(Bin 정의, Test Spec, 장비 매뉴얼, 과거 이슈 8D 리포트, 전산 에러 조치).",
            {"query": {"type": "string"}}, ["query"]),
    _strict("ontology_lookup",
            "Test Item Ontology 조회: 대분류/중분류, 측정 원리(mechanism), 이 항목이 screen하는 fail Bin.",
            {"test_name": {"type": "string"}}, ["test_name"]),
    _strict("similar_failure_analysis",
            "Ontology + 과거 분석 이력 DB + 지식 위키를 결합해 해당 test item/Bin의 유사 불량 사례 정리.",
            {"test_name": {"type": "string"}, "bin_no": {"type": ["integer", "null"]}}, ["test_name", "bin_no"]),
    _strict("inspect_chip",
            "특정 chip(die) 하나의 근거: 15개 측정값 vs spec limit(out-of-spec/marginal), lot·site 분포 대비 z-score, "
            "Bin, edge 반경, 인접 die 불량률, 같은 wafer/site 불량률. 기본 현황의 target_chip은 이미 이 결과를 담고 있으니 "
            "다시 호출하지 말고, 이웃 die나 비교 대상 die를 볼 때 사용. chip_id 형식 {lot}_W{wafer 2자리}_D{x}_{y}.",
            {"chip_id": {"type": "string"}}, ["chip_id"]),
    _strict("chip_outlier_scatter",
            "대상 chip의 특정 test item outlier 수준 산점도(같은 wafer die를 좌표 순으로, spec limit·lot 평균±3σ, 대상 chip 빨간 별). "
            "target_chip의 outlier_items는 이미 자동 생성되므로 다른 item을 추가로 볼 때만 사용.",
            {"chip_id": {"type": "string"}, "test_name": {"type": "string"}}, ["chip_id", "test_name"]),
    _strict("compare_with_lot",
            "다른 Lot과 Bin 비율 차이 비교(commonality). 정상 Lot 대비 무엇이 달라졌는지 볼 때. other_lot_id는 trend_vs_history 결과의 lot_id 사용.",
            {"other_lot_id": {"type": "string"}}, ["other_lot_id"]),
    _strict("finish_analysis",
            "분석 종료. 지금까지의 근거로 결론/원인 가설/조치를 정리한다. 반드시 마지막에 한 번 호출.",
            {
                "conclusion": {"type": "string", "description": "한국어 3~6문장 결론. 수치는 tool 결과에서만 인용."},
                "root_cause_hypotheses": {
                    "type": "array",
                    "items": {
                        "type": "object",
                        "properties": {"hypothesis": {"type": "string"}, "evidence": {"type": "string"}, "confidence": _CONFIDENCE},
                        "required": ["hypothesis", "evidence", "confidence"],
                        "additionalProperties": False,
                    },
                },
                "recommended_actions": {"type": "array", "items": {"type": "string"}},
                "confidence": _CONFIDENCE,
            },
            ["conclusion", "root_cause_hypotheses", "recommended_actions", "confidence"]),
]


def _records(df: pd.DataFrame, n: int = 5) -> list[dict]:
    return json.loads(df.head(n).to_json(orient="records", force_ascii=False))


def _skill_summary(result) -> dict:
    data = result.data if isinstance(result.data, dict) else {}
    return {"summary": result.summary, **{k: v for k, v in data.items() if not isinstance(v, pd.DataFrame)}}


class AnalysisToolbox:
    def __init__(self, ctx_factory: CtxFactory, lot_id: str, chip_id: str | None = None) -> None:
        self.ctx = ctx_factory
        self.lot_id = lot_id
        self.chip_id = chip_id
        self._ontology_cache: dict[str, dict] = {}
        self._chip_cache: dict[str, dict] = {}
        self.findings: dict[str, Any] = {}
        self.knowledge_excerpts: list[dict] = []
        self._knowledge_hits: list = []
        self._die_df: pd.DataFrame | None = None
        self._wafer_df: pd.DataFrame | None = None
        self._bin_df: pd.DataFrame | None = None
        self._product: str | None = None
        self.top_bin_no: int | None = None
        self.lot_yield_pct: float | None = None
        self.worst_wafer_id: str | None = None
        self.pattern: str | None = None
        self.signature_test: str | None = None
        self.category_major: str | None = None
        self.category_minor: str | None = None

    # -- cached data loads --------------------------------------------------
    def die_df(self) -> pd.DataFrame:
        if self._die_df is None:
            self._die_df = execute_tool(self.ctx("test_data_analysis"), "stdf.parse", lot_id=self.lot_id).data
        return self._die_df

    def wafer_df(self) -> pd.DataFrame:
        if self._wafer_df is None:
            self._wafer_df = execute_tool(self.ctx("test_data_analysis"), "yield_db.query",
                                          sql=f"SELECT * FROM wafer WHERE lot_id = '{self.lot_id}'").data
        return self._wafer_df

    def bin_df(self) -> pd.DataFrame:
        if self._bin_df is None:
            self._bin_df = execute_tool(self.ctx("test_data_analysis"), "yield_db.query",
                                        sql=f"SELECT * FROM bin_summary WHERE lot_id = '{self.lot_id}'").data
        return self._bin_df

    def product(self) -> str | None:
        if self._product is None:
            meta = execute_tool(self.ctx("test_data_analysis"), "yield_db.query",
                                sql=f"SELECT product FROM lot WHERE lot_id = '{self.lot_id}'").data
            self._product = str(meta.iloc[0]["product"]) if not meta.empty else ""
        return self._product or None

    # -- seed step (always run, deterministic) --------------------------------
    def overview(self) -> dict:
        y = execute_skill(self.ctx("test_data_analysis"), "yield-analysis", "LOCAL", yield_analysis.compute, wafer_df=self.wafer_df())
        p = execute_skill(self.ctx("test_data_analysis"), "bin-pareto", "LOCAL", bin_pareto.compute, bin_df=self.bin_df())
        self.findings["yield"] = _skill_summary(y)
        self.findings["bin_pareto"] = _skill_summary(p)
        self.lot_yield_pct = y.data["lot_yield_pct"]
        self.top_bin_no = int(p.data["top_bin_no"])
        self.signature_test = BIN_SIGNATURE_TEST.get(self.top_bin_no)
        die_df = self.die_df()
        test_items = [c for c in die_df.columns if c not in
                      ("lot_id", "wafer_id", "wafer_no", "chip_id", "die_x", "die_y", "site", "tester_id",
                       "hard_bin", "soft_bin", "bin_name")]
        overview = {
            "lot_id": self.lot_id,
            "yield": {**self.findings["yield"], "worst_wafers": _records(y.data["wafer_table"], 3)},
            "bin_pareto": {**self.findings["bin_pareto"], "pareto": _records(p.data["pareto_table"], 5)},
            "top_bin_definition": BIN_BY_NO[self.top_bin_no].description if self.top_bin_no in BIN_BY_NO else None,
            "signature_test_for_top_bin": self.signature_test,
            "die_count": len(die_df),
            "test_items": test_items,
            "testers": sorted(die_df["tester_id"].unique().tolist()) if "tester_id" in die_df else [],
        }
        if self.chip_id:
            # chip-level request: the chip's own evidence is part of the seed,
            # so the planner reasons about *this die* from step 1
            overview["target_chip"] = self._act_inspect_chip(self.chip_id)
        return overview

    # -- actions --------------------------------------------------------------
    def dispatch(self, name: str, params: dict) -> tuple[dict, bool]:
        handler = getattr(self, f"_act_{name}", None)
        if handler is None:
            return {"error": f"unknown tool '{name}'"}, True
        try:
            return handler(**params), False
        except Exception as exc:  # noqa: BLE001 - surfaced to the model as is_error
            return {"error": f"{type(exc).__name__}: {exc}"}, True

    def _act_wafer_spatial_stats(self) -> dict:
        r = execute_skill(self.ctx("test_data_analysis"), "wafermap-analysis", "LOCAL", wafermap_analysis.compute, die_df=self.die_df())
        self.worst_wafer_id = r.data["worst_wafer_id"]
        self.findings.setdefault("spatial", {})["summary"] = r.summary
        self.findings["spatial"]["worst_wafer_id"] = self.worst_wafer_id
        return {"summary": r.summary, "worst_wafer_id": self.worst_wafer_id, "top_wafers": _records(r.data["stats_table"], 5)}

    def _act_render_wafer_map(self, wafer_id: str) -> dict:
        img = execute_tool(self.ctx("test_data_analysis"), "wafermap.render", die_df=self.die_df(), wafer_id=wafer_id)
        pat = execute_tool(self.ctx("test_data_analysis"), "pattern.classify", die_df=self.die_df(), wafer_id=wafer_id)
        self.pattern = pat.data.get("pattern")
        spatial = self.findings.setdefault("spatial", {})
        spatial.update({"worst_wafer_id": wafer_id, "pattern": pat.data, "chart_path": img.data,
                        "summary": spatial.get("summary", pat.summary)})
        return {"wafer_id": wafer_id, "pattern": pat.data, "image": img.summary}

    def _act_site_correlation(self, focus_bin_no: int | None) -> dict:
        r = execute_skill(self.ctx("test_data_analysis"), "site-correlation", "LOCAL", site_correlation.compute,
                          die_df=self.die_df(), focus_bin_no=focus_bin_no)
        self.findings["site_correlation"] = _skill_summary(r)
        return {"summary": r.summary, "sites": _records(r.data["site_table"], 4)}

    def _act_tester_correlation(self, focus_test_name: str | None) -> dict:
        r = execute_skill(self.ctx("test_data_analysis"), "tester-correlation", "LOCAL", tester_correlation.compute,
                          die_df=self.die_df(), focus_test_name=focus_test_name)
        self.findings["tester_correlation"] = _skill_summary(r)
        return {"summary": r.summary, "testers": _records(r.data["tester_table"], 4)}

    def _act_parametric_cpk(self) -> dict:
        r = execute_skill(self.ctx("test_data_analysis"), "parametric-analysis", "LOCAL", parametric_analysis.compute, die_df=self.die_df())
        table = r.data["cpk_table"]
        worst = table.iloc[0] if not table.empty else None
        self.findings["outlier"] = {
            "summary": r.summary,
            "worst_test_name": str(worst["test_name"]) if worst is not None else None,
            "worst_cpk": float(worst["cpk"]) if worst is not None else None,
            "marginal_count": int(table["marginal"].sum()) if not table.empty else 0,
            "chart_path": (self.findings.get("outlier") or {}).get("chart_path"),
        }
        return {"summary": r.summary, "worst_items": _records(table, 6)}

    def _act_scatter_chart(self, test_name: str) -> dict:
        r = execute_tool(self.ctx("test_data_analysis"), "chart.scatter", die_df=self.die_df(), test_name=test_name)
        self.findings.setdefault("outlier", {"summary": ""})["chart_path"] = r.data
        self.findings["outlier"].setdefault("worst_test_name", test_name)
        return {"test_name": test_name, "image": r.summary}

    def _act_trend_vs_history(self) -> dict:
        product = self.product()
        if not product:
            return {"summary": "product 정보가 없어 과거 Lot 비교를 할 수 없습니다.", "history": []}
        hist = execute_tool(self.ctx("test_data_analysis"), "lot_history.query", product=product, exclude_lot_id=self.lot_id, limit=5)
        r = execute_skill(self.ctx("test_data_analysis"), "trend-analysis", "LOCAL", trend_analysis.compute,
                          current_lot_id=self.lot_id, current_yield_pct=self.lot_yield_pct,
                          current_top_bin_no=self.top_bin_no, history_df=hist.data)
        self.findings["trend"] = _skill_summary(r)
        return {"summary": r.summary, "history": _records(hist.data, 5)}

    def _act_knowledge_search(self, query: str) -> dict:
        r = execute_tool(self.ctx("orchestrator"), "knowledge.search", query=query)
        hits = r.data or []
        self._knowledge_hits = hits
        for h in hits:
            entry = excerpt_from_hit(h)
            if entry not in self.knowledge_excerpts:
                self.knowledge_excerpts.append(entry)
        return {"hits": [{"source": h.source, "category": h.category, "excerpt": h.text[:400],
                          "confidence": h.confidence, "source_status": h.source_status} for h in hits]}

    def _ontology(self, test_name: str) -> dict:
        # the model and similar_failure_analysis both ask for the same test
        # item — look it up once per turn
        if test_name not in self._ontology_cache:
            r = execute_tool(self.ctx("orchestrator"), "ontology.lookup", test_name=test_name)
            self._ontology_cache[test_name] = r.data
            self.category_major = r.data.get("category_major")
            self.category_minor = r.data.get("category_minor")
        return self._ontology_cache[test_name]

    def _act_ontology_lookup(self, test_name: str) -> dict:
        return self._ontology(test_name)

    def _act_inspect_chip(self, chip_id: str) -> dict:
        if chip_id in self._chip_cache:  # same die asked twice (e.g. target already in the seed)
            return self._chip_cache[chip_id]
        r = execute_skill(self.ctx("test_data_analysis"), "chip-inspection", "LOCAL", chip_inspection.compute,
                          die_df=self.die_df(), chip_id=chip_id)
        summary = _skill_summary(r)
        table = r.data["measurements"]
        out = {**summary, "measurements": _records(table[table["status"] != "ok"], 8) or _records(table, 3)}
        if chip_id == self.chip_id:
            # the target's outlier items get their scatter plots up front — the
            # user asked to *see* how far off the chip is, not just read a z-score
            out["scatter"] = [self._act_chip_outlier_scatter(chip_id, t) for t in summary.get("outlier_items", [])]
            summary["scatter_paths"] = [s["path"] for s in out["scatter"]]
            self.findings["chip"] = summary
        self._chip_cache[chip_id] = out
        return out

    def _act_chip_outlier_scatter(self, chip_id: str, test_name: str) -> dict:
        r = execute_tool(self.ctx("test_data_analysis"), "chart.chip_scatter", die_df=self.die_df(), chip_id=chip_id, test_name=test_name)
        return {"test_name": test_name, "z_vs_lot": r.data["z_vs_lot"], "path": r.data["path"], "image": r.summary}

    def _act_similar_failure_analysis(self, test_name: str, bin_no: int | None) -> dict:
        onto_data = self._ontology(test_name)
        onto = type("_R", (), {"data": onto_data})()
        cases = execute_tool(self.ctx("orchestrator"), "case_history.search", test_name=test_name, bin_no=bin_no)
        if not self._knowledge_hits:
            bin_name = BIN_BY_NO[bin_no].bin_name if bin_no in BIN_BY_NO else ""
            self._act_knowledge_search(f"{test_name} Bin {bin_no} {bin_name} 불량 원인 사례")
        r = execute_skill(self.ctx("test_data_analysis"), "similar-failure-analysis", "LOCAL", similar_failure_analysis.compute,
                          test_name=test_name, ontology=onto.data, knowledge_hits=self._knowledge_hits,
                          case_history_hits=cases.data or [])
        self.findings["similar_failure"] = _skill_summary(r)
        return {"summary": r.summary, "related_bins": r.data["related_bins"],
                "similar_cases": r.data["similar_cases"][:4]}

    def _act_compare_with_lot(self, other_lot_id: str) -> dict:
        # one ctx per execution — each ctx() call allocates the next step_index
        other_bin = execute_tool(self.ctx("test_data_analysis"), "yield_db.query",
                                 sql=f"SELECT * FROM bin_summary WHERE lot_id = '{other_lot_id}'").data
        other_wafer = execute_tool(self.ctx("test_data_analysis"), "yield_db.query",
                                   sql=f"SELECT * FROM wafer WHERE lot_id = '{other_lot_id}'").data
        if other_wafer.empty:
            raise ValueError(f"Lot '{other_lot_id}' not found")
        r = execute_skill(self.ctx("test_data_analysis"), "lot-comparison", "LOCAL", lot_comparison.compute,
                          lot_a_id=self.lot_id, lot_a_bin_df=self.bin_df(), lot_a_total_die=int(self.wafer_df()["total_die"].sum()),
                          lot_b_id=other_lot_id, lot_b_bin_df=other_bin, lot_b_total_die=int(other_wafer["total_die"].sum()))
        self.findings["lot_comparison"] = _skill_summary(r)
        return {"summary": r.summary, "top_deltas": _records(r.data["comparison_table"], 5)}
