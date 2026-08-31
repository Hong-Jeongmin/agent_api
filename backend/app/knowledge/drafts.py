"""ENGR 초안 → 관리자 승인 → 위키 기록 → RAG 재색인.

설계상 중요한 점 하나: 초안 검증은 `wiki.lint.lint_doc`을 그대로 호출한다. 초안을
마크다운으로 렌더링하고 실제 파서로 다시 읽은 뒤 검사하므로, **승인 화면이 통과시킨
문서는 반드시 `wiki_lint`도 통과한다.** 규칙 사본이 없으니 둘이 어긋날 수 없다.

승인이 곧 색인이다 — 관리자가 승인하면 그 자리에서 파일이 쓰이고 인덱스가 재빌드된다.
승인 전 초안은 위키 파일로 존재하지 않으므로 챗봇이 볼 수 없다.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

from sqlalchemy.orm import Session

from backend.app.core.config import get_settings
from backend.app.core.db import KnowledgeDraft
from backend.app.rag.ingest import build_index
from backend.app.rag.vector_store import reset_vector_store_cache
from backend.app.wiki import schema
from backend.app.wiki.lint import Issue, lint_doc
from backend.app.wiki.parser import parse_text, render_frontmatter
from backend.app.wiki.repository import Wiki, load_wiki

# 사람이 쓰는 디렉토리만 허용한다. 생성기·런타임 소유 디렉토리에 쓰면 다음
# run_generate_all 때 사라지므로 애초에 고를 수 없어야 한다.
TARGET_CATEGORIES = ("concepts", "runbooks", "cases")
CATEGORY_FOR_TYPE = {"concept": "concepts", "reference": "concepts",
                     "runbook": "runbooks", "case": "cases"}
DRAFT_DOC_TYPES = tuple(CATEGORY_FOR_TYPE)   # `query`는 golden 경로가 담당한다

STATUS_DRAFT, STATUS_SUBMITTED, STATUS_PUBLISHED, STATUS_REJECTED = (
    "draft", "submitted", "published", "rejected")

_UNSAFE = re.compile(r"[^0-9A-Za-z가-힣._-]+")


def _lines(value: str) -> list[str]:
    """줄바꿈 또는 쉼표로 구분된 입력을 리스트로."""
    parts: list[str] = []
    for chunk in (value or "").replace(",", "\n").splitlines():
        item = chunk.strip()
        if item and item not in parts:
            parts.append(item)
    return parts


def draft_filename(draft: KnowledgeDraft) -> str:
    """제목에서 파일명을 만든다. 한글은 남기고 경로에 위험한 문자만 걷어낸다."""
    stem = _UNSAFE.sub("-", (draft.title or "untitled").strip()).strip("-").lower()
    return f"{stem or 'untitled'}.md"


def draft_slug(draft: KnowledgeDraft, wiki: Wiki | None = None) -> str:
    category = draft.category if draft.category in TARGET_CATEGORIES else "concepts"
    slug = f"{category}/{draft_filename(draft)}".removesuffix(".md")
    # 같은 제목의 문서가 이미 있으면 초안 id를 덧붙여 덮어쓰기를 막는다
    wiki = wiki if wiki is not None else load_wiki()
    if slug in wiki.docs and wiki.docs[slug].path != draft.doc_path:
        slug = f"{slug}-{draft.id[:6]}"
    return slug


def render_draft(draft: KnowledgeDraft) -> str:
    """초안을 위키 문서 마크다운으로. 실제로 디스크에 쓰이는 바로 그 내용."""
    today = datetime.now(timezone.utc).date().isoformat()
    header = render_frontmatter(
        title=draft.title or "(제목 없음)",
        type=draft.doc_type,
        created=(draft.created_at or datetime.now(timezone.utc)).date().isoformat(),
        updated=today,
        owner=draft.author or None,
        tags=_lines(draft.tags),
        sources=_lines(draft.sources),
        source_status=draft.source_status,
        confidence=draft.confidence,
    )
    parts = [f"# {draft.title or '(제목 없음)'}", "", (draft.body or "").strip()]
    related = _lines(draft.related)
    if related:
        parts += ["", "## 관련 문서", *[f"- [[{r.removesuffix('.md')}]]" for r in related]]
    return header + "\n".join(parts).strip() + "\n"


@dataclass
class Validation:
    slug: str
    markdown: str
    issues: list[Issue]

    @property
    def errors(self) -> list[Issue]:
        return [i for i in self.issues if i.severity == "error"]

    @property
    def publishable(self) -> bool:
        return not self.errors

    def as_dict(self) -> dict:
        return {
            "slug": self.slug,
            "doc_path": f"{self.slug}.md",
            "markdown": self.markdown,
            "publishable": self.publishable,
            "issues": [{"severity": i.severity, "code": i.code, "message": i.message} for i in self.issues],
        }


def validate_draft(draft: KnowledgeDraft, wiki: Wiki | None = None) -> Validation:
    """렌더링 → 파싱 → lint. 승인 버튼이 보는 것과 wiki_lint가 보는 것이 같다."""
    wiki = wiki if wiki is not None else load_wiki()
    slug = draft_slug(draft, wiki)
    markdown = render_draft(draft)
    issues: list[Issue] = []

    if not (draft.title or "").strip():
        issues.append(Issue("error", slug, "no-title", "제목이 필요합니다"))
    if not (draft.body or "").strip():
        issues.append(Issue("error", slug, "no-body", "본문이 비어 있습니다"))
    if draft.category not in TARGET_CATEGORIES:
        issues.append(Issue("error", slug, "bad-category",
                            f"저장 위치는 {', '.join(TARGET_CATEGORIES)} 중 하나여야 합니다 "
                            "(나머지 디렉토리는 생성기·런타임 소유)"))
    if draft.doc_type not in DRAFT_DOC_TYPES:
        issues.append(Issue("error", slug, "bad-draft-type",
                            f"초안 종류는 {', '.join(DRAFT_DOC_TYPES)} 중 하나여야 합니다 "
                            "(query는 👎 교정 경로가 담당)"))

    issues += lint_doc(wiki, parse_text(markdown, f"{slug}.md"))
    return Validation(slug=slug, markdown=markdown, issues=issues)


def publish_draft(session: Session, draft: KnowledgeDraft, reviewer: str = "") -> dict:
    """승인 = 위키에 기록 + 재색인. 이 시점부터 챗봇이 검색할 수 있다."""
    if draft.status != STATUS_SUBMITTED:
        raise ValueError("제출된(submitted) 초안만 승인할 수 있습니다.")
    validation = validate_draft(draft)
    if not validation.publishable:
        raise ValueError("검증 오류가 남아 있어 승인할 수 없습니다: "
                         + "; ".join(i.message for i in validation.errors))

    root: Path = get_settings().knowledge_wiki_dir
    path = root / f"{validation.slug}.md"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(validation.markdown, encoding="utf-8")

    chunk_count = build_index()
    reset_vector_store_cache()

    draft.status = STATUS_PUBLISHED
    draft.doc_path = f"{validation.slug}.md"
    draft.reviewer = reviewer or draft.reviewer
    draft.published_at = datetime.now(timezone.utc)
    draft.updated_at = draft.published_at
    session.commit()
    return {"doc_path": draft.doc_path, "index_chunks": chunk_count}


def knowledge_graph(wiki: Wiki | None = None) -> dict:
    """지식 맵이 그릴 노드/엣지. 실제 위키 링크 그래프 그대로."""
    wiki = wiki if wiki is not None else load_wiki()
    nodes, edges = [], []
    for slug, doc in sorted(wiki.docs.items()):
        nodes.append({
            "id": slug,
            "title": doc.title,
            "category": doc.category,
            "doc_type": doc.type,
            "confidence": doc.confidence,
            "source_status": doc.source_status,
            "generated": doc.generated,
            "indexed": doc.category not in schema.RETRIEVAL_EXCLUDED_CATEGORIES,
            "backlinks": len(wiki.backlinks.get(slug, [])),
            "links": len(doc.related),
        })
        for target in doc.related:
            resolved = wiki.resolve(target)
            if resolved:
                edges.append({"source": slug, "target": resolved})
    return {"nodes": nodes, "edges": edges,
            "categories": sorted({n["category"] for n in nodes})}
