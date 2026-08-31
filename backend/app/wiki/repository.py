"""Loads the whole wiki and resolves the [[wikilink]] graph.

The graph is what separates this from a folder of Markdown: a retrieved doc can
name its neighbours, so an answer about Bin7 can pull in the probe-card runbook
the 8D case links to without a second search hitting the same query terms.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from backend.app.core.config import get_settings
from backend.app.wiki import schema
from backend.app.wiki.parser import WikiDoc, parse_document

INDEX_FILENAME = "index.md"


@dataclass
class Wiki:
    root: Path
    docs: dict[str, WikiDoc]                 # slug -> doc
    backlinks: dict[str, list[str]]          # slug -> slugs linking to it

    def get(self, slug: str) -> WikiDoc | None:
        return self.docs.get(slug.removesuffix(".md"))

    def resolve(self, target: str) -> str | None:
        """A wikilink target -> the slug it points at, or None if broken.
        Accepts a full slug ("system_errors/E-1001_x") or a bare filename when
        it is unambiguous across the wiki."""
        t = target.strip().removesuffix(".md")
        if t in self.docs:
            return t
        matches = [s for s in self.docs if s.rsplit("/", 1)[-1] == t]
        return matches[0] if len(matches) == 1 else None

    def neighbours(self, slug: str, limit: int = 5) -> list[WikiDoc]:
        """Outbound links first, then backlinks — the doc's immediate context."""
        out: list[WikiDoc] = []
        doc = self.get(slug)
        seen = {slug}
        for target in (doc.related if doc else []):
            resolved = self.resolve(target)
            if resolved and resolved not in seen:
                seen.add(resolved)
                out.append(self.docs[resolved])
        for source in self.backlinks.get(slug, []):
            if source not in seen:
                seen.add(source)
                out.append(self.docs[source])
        return out[:limit]

    def by_type(self, doc_type: str) -> list[WikiDoc]:
        return [d for d in self.docs.values() if d.type == doc_type]


def load_wiki(root: Path | None = None) -> Wiki:
    root = Path(root or get_settings().knowledge_wiki_dir)
    docs: dict[str, WikiDoc] = {}
    if root.exists():
        for path in sorted(root.rglob("*.md")):
            if path.name == INDEX_FILENAME and path.parent == root:
                continue  # the generated index is not itself a knowledge doc
            # Obsidian keeps its config (and any scratch note it writes there)
            # under .obsidian/; those are not knowledge docs.
            if any(part.startswith(".") for part in path.relative_to(root).parts):
                continue
            doc = parse_document(path, root)
            docs[doc.slug] = doc

    wiki = Wiki(root=root, docs=docs, backlinks={})
    backlinks: dict[str, list[str]] = {}
    for slug, doc in docs.items():
        for target in doc.related:
            resolved = wiki.resolve(target)
            if resolved and resolved != slug:
                backlinks.setdefault(resolved, []).append(slug)
    wiki.backlinks = {k: sorted(set(v)) for k, v in backlinks.items()}
    return wiki


def render_index(wiki: Wiki) -> str:
    """index.md — the wiki's table of contents, grouped by doc type."""
    lines = [
        "# Domain Knowledge Wiki — Index",
        "",
        "> 이 파일은 `python -m backend.scripts.wiki_index` 가 생성합니다. 직접 편집하지 마세요.",
        "",
        f"문서 {len(wiki.docs)}건 · 링크 {sum(len(d.related) for d in wiki.docs.values())}개",
        "",
    ]
    type_labels = {
        "reference": "Reference — 스펙 · 정의",
        "runbook": "Runbook — 절차 · 조치",
        "case": "Case — 과거 사례",
        "query": "Query — 검증된 Q&A",
        "concept": "Concept — 개념",
    }
    for doc_type in schema.DOC_TYPES:
        docs = [d for d in sorted(wiki.by_type(doc_type), key=lambda d: d.path)
                if d.category not in schema.RETRIEVAL_EXCLUDED_CATEGORIES]
        if not docs:
            continue
        lines += [f"## {type_labels.get(doc_type, doc_type)}", "",
                  "| 문서 | 신뢰도 | 출처 상태 | 갱신 | 태그 |", "|---|---|---|---|---|"]
        for d in docs:
            conf = schema.CONFIDENCE_KO.get(d.confidence, d.confidence)
            status = schema.SOURCE_STATUS_KO.get(d.source_status, d.source_status)
            tags = ", ".join(d.tags[:4]) or "—"
            lines.append(f"| [[{d.slug}\\|{d.title}]] | {conf} | {status} | {d.updated or '—'} | {tags} |")
        lines.append("")

    excluded = sorted((d for d in wiki.docs.values()
                       if d.category in schema.RETRIEVAL_EXCLUDED_CATEGORIES), key=lambda d: d.path)
    if excluded:
        lines += ["## Raw — 원문 보관 (검색 색인 제외)", "",
                  "클리핑한 원문입니다. 챗봇은 이 문서들을 검색하지 않습니다 — "
                  "정리본을 `concepts/`·`runbooks/`에 작성하고 여기를 `sources`로 인용하세요.", "",
                  "| 문서 | 출처 | 수집 |", "|---|---|---|"]
        for d in excluded:
            src = d.sources[0] if d.sources else "—"
            lines.append(f"| [[{d.slug}\\|{d.title}]] | {src} | {d.updated or '—'} |")
        lines.append("")
    return "\n".join(lines).strip() + "\n"


def write_index(wiki: Wiki) -> Path:
    path = wiki.root / INDEX_FILENAME
    path.write_text(render_index(wiki), encoding="utf-8")
    return path
