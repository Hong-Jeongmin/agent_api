"""Planner: decides intent + entities for a chat turn.

Two layers:
  * `rule_plan` — keyword/regex rules. Deterministic, instant, needs no API
    key. Used alone in tests/offline demo and as the fallback/hint otherwise.
  * `llm_plan` — Claude with a structured-output schema (PlanDecision). Handles
    phrasing the rules can't ("7월 수율 안 좋았던 랏들 좀 모아줘"), extracts
    dates/lots from natural language, and can ask a clarifying question when
    a lot is required but missing or ambiguous.

Known lot ids come from the Yield DB (not the simulation constants) so the
planner works against whatever lots actually exist."""

from __future__ import annotations

import re
import sqlite3
import time
from datetime import date
from typing import Literal

from pydantic import BaseModel, Field

from backend.app.core.config import get_settings

Intent = Literal["yield_analysis", "domain_qa", "smart_report", "db_action", "chip_analysis",
                 "data_gathering", "lot_comparison", "clarify"]


class PlanDecision(BaseModel):
    intent: Intent
    lot_ids: list[str] = Field(default_factory=list)
    chip_id: str | None = None
    date_from: str | None = None
    date_to: str | None = None
    clarification: str | None = Field(default=None, description="intent=clarify일 때 사용자에게 되물을 한국어 질문")
    rationale: str = ""


_DELETE_KEYWORDS = ("삭제", "정리", "delete", "clean up", "cleanup")
_TEMP_KEYWORDS = ("임시", "temp")
_YIELD_KEYWORDS = ("수율", "yield", "bin", "불량", "원인", "왜", "분석")
_REPORT_KEYWORDS = ("리포트", "report", "보고서", "pptx", "docx")
_GATHER_KEYWORDS = ("수집", "gather", "다운로드")
_COMPARE_KEYWORDS = ("비교", "compare", " vs ")

# chip_id shape from fab_data_generator.py: f"{lot_id}_W{wafer_no:02d}_D{die_x}_{die_y}"
# e.g. "ABC123_W01_D-3_5". A word-boundary lot_id match can't fire *inside*
# this string (the "_" right after the lot_id is itself a word char).
_CHIP_ID_PATTERN = re.compile(r"\b([A-Z0-9\-]+_W\d+_D-?\d+_-?\d+)\b")
_DATE_RANGE_PATTERN = re.compile(r"(\d{4}-\d{2}-\d{2})\s*~\s*(\d{4}-\d{2}-\d{2})")

_LOT_CACHE: dict = {"ids": [], "pattern": None, "loaded_at": 0.0}
_LOT_CACHE_TTL_S = 30.0


def known_lot_ids() -> list[str]:
    now = time.monotonic()
    if _LOT_CACHE["pattern"] is not None and now - _LOT_CACHE["loaded_at"] < _LOT_CACHE_TTL_S:
        return _LOT_CACHE["ids"]
    db_path = get_settings().remote_db_path
    ids: list[str] = []
    if db_path.exists():
        conn = sqlite3.connect(db_path)
        try:
            ids = [r[0] for r in conn.execute("SELECT lot_id FROM lot ORDER BY start_time DESC").fetchall()]
        finally:
            conn.close()
    pattern = re.compile(r"\b(" + "|".join(re.escape(l) for l in ids) + r")\b") if ids else re.compile(r"(?!x)x")
    _LOT_CACHE.update(ids=ids, pattern=pattern, loaded_at=now)
    return ids


def _lot_pattern() -> re.Pattern:
    known_lot_ids()
    return _LOT_CACHE["pattern"]


def extract_lot_ids(message: str) -> list[str]:
    seen: list[str] = []
    for m in _lot_pattern().finditer(message):
        if m.group(1) not in seen:
            seen.append(m.group(1))
    return seen


def extract_lot_id(message: str) -> str | None:
    lots = extract_lot_ids(message)
    return lots[0] if lots else None


def extract_chip_id(message: str) -> str | None:
    match = _CHIP_ID_PATTERN.search(message)
    return match.group(1) if match else None


def extract_date_range(message: str) -> tuple[str, str] | None:
    match = _DATE_RANGE_PATTERN.search(message)
    return (match.group(1), match.group(2)) if match else None


def classify_intent(message: str, lot_id: str | None, *, lot_ids: list[str] | None = None,
                    date_range: tuple[str, str] | None = None) -> str:
    lower = message.lower()
    lot_ids = lot_ids if lot_ids is not None else ([lot_id] if lot_id else [])

    def has(keywords: tuple[str, ...]) -> bool:
        return any(k in lower or k in message for k in keywords)

    if any(k in message for k in _DELETE_KEYWORDS) and any(k in message for k in _TEMP_KEYWORDS):
        return "db_action"
    if len(lot_ids) >= 2 and has(_COMPARE_KEYWORDS):
        return "lot_comparison"
    if has(_GATHER_KEYWORDS) and (lot_ids or date_range):
        return "data_gathering"
    if lot_id and has(_YIELD_KEYWORDS):
        return "yield_analysis"
    if has(_REPORT_KEYWORDS):
        return "smart_report"
    return "domain_qa"


def rule_plan(message: str) -> PlanDecision:
    chip_id = extract_chip_id(message)
    lot_ids = extract_lot_ids(message)
    date_range = extract_date_range(message)
    if chip_id:
        return PlanDecision(intent="chip_analysis", chip_id=chip_id, rationale="chip_id pattern matched")
    intent = classify_intent(message, lot_ids[0] if lot_ids else None, lot_ids=lot_ids, date_range=date_range)
    return PlanDecision(
        intent=intent, lot_ids=lot_ids,
        date_from=date_range[0] if date_range else None, date_to=date_range[1] if date_range else None,
        rationale="keyword rules",
    )


_PLANNER_SYSTEM = """당신은 WATI(Wafer Test AI Orchestrator)의 Planner입니다. 사용자 메시지(와 최근 대화 맥락)를 읽고
어떤 작업(intent)을 실행할지와 필요한 엔티티를 구조화해 반환합니다.

intent 정의:
- yield_analysis: 특정 LOT의 수율/불량/원인 분석 (LOT 1개 필요)
- smart_report: 특정 LOT의 분석 리포트 생성 (LOT 1개 필요)
- chip_analysis: 특정 chip(die) 불량 분석 → chip_id 필요 (형식 {LOT}_W{wafer 2자리}_D{x}_{y})
- data_gathering: test data 수집/다운로드 — LOT 1개 또는 날짜 범위(date_from/date_to, YYYY-MM-DD)
- lot_comparison: LOT 2개 비교
- db_action: 임시 데이터 삭제 등 DB 변경 작업
- domain_qa: 도메인 지식 질문(Bin 정의, Test Spec, 장비, 전산 에러 조치 등) — LOT 불필요
- clarify: LOT/chip이 필요한데 없거나 여러 후보 중 어느 것인지 불명확할 때. clarification에 되물을 질문을 쓴다.

규칙:
- lot_ids에는 '알려진 LOT 목록'에 있는 id만 넣는다. 대화 맥락에서 직전에 다루던 LOT을 가리키는 표현("그 랏", "이거", "방금 것")은 그 LOT으로 해석한다.
- 날짜는 오늘 날짜 기준으로 해석한다(예: "7월" → 해당 연도 07-01~07-31).
- rationale은 한 문장.
"""


def llm_plan(llm, message: str, history: str, hint: PlanDecision) -> PlanDecision:
    known = known_lot_ids()
    user = (
        f"오늘: {date.today().isoformat()}\n알려진 LOT 목록: {', '.join(known)}\n\n"
        f"[최근 대화 맥락]\n{history or '(없음)'}\n\n"
        f"[규칙 기반 1차 판단 — 참고용] {hint.model_dump_json(exclude_none=True)}\n\n"
        f"[사용자 메시지]\n{message}"
    )
    decision: PlanDecision = llm.parse(system=_PLANNER_SYSTEM, user=user, output_format=PlanDecision)
    decision.lot_ids = [l for l in decision.lot_ids if l in known]
    if decision.chip_id and extract_chip_id(decision.chip_id) != decision.chip_id:
        decision.chip_id = None
    needs_lot = {"yield_analysis": 1, "smart_report": 1, "lot_comparison": 2}
    if decision.intent in needs_lot and len(decision.lot_ids) < needs_lot[decision.intent]:
        decision.intent = "clarify"
        decision.clarification = decision.clarification or "어느 LOT을 대상으로 할지 알려주세요. (예: " + ", ".join(known[:3]) + ")"
    if decision.intent == "chip_analysis" and not decision.chip_id:
        decision.intent = "clarify"
        decision.clarification = decision.clarification or "분석할 chip id를 알려주세요. (형식: ABC123_W01_D0_0)"
    if decision.intent == "data_gathering" and not decision.lot_ids and not (decision.date_from and decision.date_to):
        decision.intent = "clarify"
        decision.clarification = decision.clarification or "수집할 LOT 또는 날짜 범위를 알려주세요."
    return decision


def plan(message: str, history: str, llm) -> PlanDecision:
    """Rule plan first (always available); refine with the LLM when one is
    configured. Any LLM/API failure degrades to the rule plan."""
    hint = rule_plan(message)
    if not hasattr(llm, "parse"):
        return hint
    try:
        return llm_plan(llm, message, history, hint)
    except Exception:  # noqa: BLE001 - planner must never take the turn down
        hint.rationale += " (LLM planner unavailable — rule fallback)"
        return hint
