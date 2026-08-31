"""Approval policy — design doc 7.5:
  항상 승인: DB write/delete, 사외 데이터 전송, 원본 STDF 삭제
  조건부 승인: 대용량 쿼리(>100만 행), 대용량 다운로드(>5GB), 외부 경로 파일 쓰기
  자동 실행: 읽기 전용 조회, Local 분석, 렌더링
"""

from __future__ import annotations

from dataclasses import dataclass

from backend.app.core.config import get_settings

ALWAYS_APPROVAL_REASONS = {
    "db.write": "DB 쓰기 작업은 항상 승인이 필요합니다.",
    "db.delete": "DB 삭제 작업은 항상 승인이 필요합니다.",
}


@dataclass
class ApprovalDecision:
    requires_approval: bool
    risk_level: str  # Low | Medium | High
    reason: str


def evaluate_always(tool_name: str) -> ApprovalDecision:
    reason = ALWAYS_APPROVAL_REASONS.get(tool_name, "이 작업은 항상 승인이 필요합니다.")
    return ApprovalDecision(True, "High", reason)


def evaluate_conditional(tool_name: str, *, row_count: int = 0, size_bytes: int = 0, outside_workspace: bool = False, external: bool = False) -> ApprovalDecision:
    settings = get_settings()
    if tool_name == "yield_db.query" and row_count > settings.hitl_large_query_rows:
        return ApprovalDecision(True, "Medium", f"조회 예상 행수({row_count:,})가 대용량 기준({settings.hitl_large_query_rows:,}행)을 초과합니다.")
    if tool_name == "tester.fetch" and size_bytes > settings.hitl_large_download_bytes:
        gb = settings.hitl_large_download_bytes / (1024**3)
        return ApprovalDecision(True, "Medium", f"다운로드 용량이 {gb:.0f}GB를 초과합니다.")
    if tool_name == "file.write" and outside_workspace:
        return ApprovalDecision(True, "Medium", "Workspace 외부 경로에 파일을 씁니다.")
    if tool_name == "report.export" and external:
        return ApprovalDecision(True, "Medium", "사외로 전송되는 리포트는 승인이 필요합니다.")
    return ApprovalDecision(False, "Low", "")
