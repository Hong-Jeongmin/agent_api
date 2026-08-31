"""Structural checks over the wiki — the guard rail that keeps retrieval honest.

A broken [[link]] or a missing `confidence:` is not a cosmetic problem here: the
answer path prints the source status it reads off each doc, so an unlabelled doc
would be quoted to the user with a confidence nobody actually assigned. Run via
`python -m backend.scripts.wiki_lint` (non-zero exit on errors).
"""

from __future__ import annotations

from dataclasses import dataclass

from backend.app.wiki import schema
from backend.app.wiki.parser import WikiDoc
from backend.app.wiki.repository import Wiki, load_wiki

# The wiki-model guidance: 2~5 related links per doc. Below the floor a doc is
# an island retrieval can never expand from; far above it the links stop
# carrying signal. Only the broken-link check is an error — the rest are hints.
MIN_LINKS = 1
MAX_LINKS = 8


@dataclass
class Issue:
    severity: str   # "error" | "warning"
    doc: str
    code: str
    message: str


def lint_wiki(wiki: Wiki | None = None) -> list[Issue]:
    wiki = wiki or load_wiki()
    issues: list[Issue] = []
    for _slug, doc in sorted(wiki.docs.items()):
        issues += lint_doc(wiki, doc)
    return issues


def lint_doc(wiki: Wiki, doc: WikiDoc) -> list[Issue]:
    """Checks one document against the contract.

    Split out from lint_wiki so the draft-approval screen can run the very same
    rules on a document that is not on disk yet — a draft that passes review is
    therefore a document that passes lint, with no second copy of the rules to
    drift.
    """
    issues: list[Issue] = []
    slug = doc.slug

    if not doc.has_frontmatter:
        issues.append(Issue("warning", slug, "no-frontmatter",
                            f"frontmatter 없음 — 디렉토리 기본값({doc.type}/{doc.source_status}/{doc.confidence})으로 처리됨"))
    else:
        missing = [f for f in schema.REQUIRED_FIELDS if not doc.raw_frontmatter.get(f)]
        if missing:
            issues.append(Issue("error", slug, "missing-field",
                                f"필수 frontmatter 필드 누락: {', '.join(missing)}"))

    if doc.type not in schema.DOC_TYPES:
        issues.append(Issue("error", slug, "bad-type",
                            f"type '{doc.type}' 은 허용되지 않음 (허용: {', '.join(schema.DOC_TYPES)})"))
    if doc.source_status not in schema.SOURCE_STATUS:
        issues.append(Issue("error", slug, "bad-source-status",
                            f"source_status '{doc.source_status}' 은 허용되지 않음"))
    if doc.confidence not in schema.CONFIDENCE:
        issues.append(Issue("error", slug, "bad-confidence",
                            f"confidence '{doc.confidence}' 은 허용되지 않음 (허용: {', '.join(schema.CONFIDENCE)})"))

    for target in doc.related:
        if wiki.resolve(target) is None:
            issues.append(Issue("error", slug, "broken-link", f"깨진 위키링크: [[{target}]]"))

    inbound = len(wiki.backlinks.get(slug, []))
    if len(doc.related) + inbound < MIN_LINKS:
        # For a clipping this is the useful signal: it was saved but never
        # written up, so nothing cites it and retrieval cannot reach it.
        message = ("클리핑만 되어 있고 정리본이 없음 — concepts/ 또는 runbooks/에 정리본을 쓰고 "
                   "이 문서를 인용하세요"
                   if doc.category in schema.RETRIEVAL_EXCLUDED_CATEGORIES
                   else "다른 문서와 연결되지 않음 — 관련 문서 링크를 최소 1개 추가하세요")
        issues.append(Issue("warning", slug, "orphan", message))
    if len(doc.related) > MAX_LINKS:
        issues.append(Issue("warning", slug, "too-many-links",
                            f"위키링크 {len(doc.related)}개 — {MAX_LINKS}개 이하를 권장"))

    return issues


def format_report(issues: list[Issue]) -> str:
    errors = [i for i in issues if i.severity == "error"]
    warnings = [i for i in issues if i.severity == "warning"]
    lines = [f"wiki lint: 오류 {len(errors)}건, 경고 {len(warnings)}건"]
    for i in errors + warnings:
        mark = "ERROR" if i.severity == "error" else "warn "
        lines.append(f"  [{mark}] {i.doc} · {i.code}: {i.message}")
    return "\n".join(lines)
