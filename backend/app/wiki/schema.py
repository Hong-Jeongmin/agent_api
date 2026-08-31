"""The frontmatter contract every wiki doc is held to.

Two fields carry the weight, as in the LLM-wiki model this follows:
`source_status` (where the claim came from) and `confidence` (how much the bot
should lean on it). They let one answer say "per the Bin spec (official)" and
"a past 8D observed, but did not prove, ..." instead of flattening both into
undifferentiated retrieved text.
"""

from __future__ import annotations

DOC_TYPES = ("concept", "reference", "runbook", "case", "query")
"""concept: 재사용 개념 · reference: 스펙/정의 표 · runbook: 절차·조치
case: 과거 사례(8D) · query: 검증된 Q&A 기록"""

SOURCE_STATUS = ("official", "primary", "compiled-research", "verified-operation")
"""official: 사내 공식 스펙/매뉴얼 · primary: 1차 원본 데이터
compiled-research: 여러 출처를 정리한 해석 · verified-operation: 현장에서 효과 검증됨"""

CONFIDENCE = ("high", "medium", "low")

CONFIDENCE_KO = {"high": "높음", "medium": "중간", "low": "낮음"}
SOURCE_STATUS_KO = {
    "official": "공식 문서",
    "primary": "1차 자료",
    "compiled-research": "정리·해석",
    "verified-operation": "현장 검증",
}

CONFIDENCE_RANK = {"low": 0, "medium": 1, "high": 2}

REQUIRED_FIELDS = ("title", "type", "source_status", "confidence")

# Directories the doc generator owns. Anything written here by hand is
# destroyed on the next `run_generate_all`; edit the generator instead. Docs in
# these directories carry `generated: true` so it is visible while editing.
GENERATED_CATEGORIES = frozenset({
    "bin_definitions", "test_program_specs", "test_item_ontology",
    "equipment_manuals", "system_errors", "issue_reports", "glossary",
})

# Held in the wiki — linked, linted, listed in the index — but never indexed
# for retrieval. `raw/` is the clipped original an author has not yet read and
# judged; letting it answer questions puts an unvetted web page ahead of a
# closed 8D case that verified its own fix (measured: it ranked first).
# Interpretation belongs in concepts/ and runbooks/, which cite the raw doc.
RETRIEVAL_EXCLUDED_CATEGORIES = frozenset({"raw"})

# Directory -> default (type, source_status, confidence) for docs that predate
# the frontmatter contract. Keeps legacy or hand-dropped files retrievable and
# honestly labelled instead of silently trusted; wiki lint still reports them.
CATEGORY_DEFAULTS = {
    # --- generated: the doc generator writes these ---
    "bin_definitions": ("reference", "official", "high"),
    "test_program_specs": ("reference", "official", "high"),
    "test_item_ontology": ("reference", "official", "high"),
    "equipment_manuals": ("runbook", "official", "high"),
    "system_errors": ("runbook", "official", "high"),
    "issue_reports": ("case", "verified-operation", "medium"),
    "glossary": ("reference", "official", "high"),
    # --- runtime: written when an expert approves a 👎 correction ---
    "golden": ("query", "verified-operation", "high"),
    # --- authored by hand (Obsidian). Defaults are deliberately cautious:
    #     a doc nobody labelled is not a doc anyone verified. ---
    "raw": ("reference", "primary", "low"),
    "concepts": ("concept", "compiled-research", "medium"),
    "runbooks": ("runbook", "compiled-research", "medium"),
    "cases": ("case", "verified-operation", "medium"),
}
DEFAULT_TRIPLE = ("concept", "compiled-research", "low")


def defaults_for(category: str) -> tuple[str, str, str]:
    return CATEGORY_DEFAULTS.get(category, DEFAULT_TRIPLE)


def meets_confidence(value: str, minimum: str) -> bool:
    return CONFIDENCE_RANK.get(value, 0) >= CONFIDENCE_RANK.get(minimum, 0)
