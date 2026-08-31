"""Reads one Markdown file into a WikiDoc: YAML frontmatter, body, wikilinks.

Docs without frontmatter still parse — type/source_status/confidence fall back
to the directory defaults in schema.py and `has_frontmatter` is False, so the
retrieval path keeps working during a migration while `wiki lint` lists exactly
what still needs a header.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date, datetime
from pathlib import Path

import yaml

from backend.app.wiki import schema

FRONTMATTER_RE = re.compile(r"\A---\r?\n(.*?)\r?\n---\r?\n?", re.DOTALL)
WIKILINK_RE = re.compile(r"\[\[([^\]|#]+?)(?:#[^\]|]*)?(?:\|([^\]]*))?\]\]")
# Legacy metadata line, e.g. "> 문서버전: v3 · 최종 개정: 2026-06-15 · 담당: Test Engineering Team"
LEGACY_DATE_RE = re.compile(r"(?:최종 개정|갱신|승인일|종결일)\s*[:：]\s*(\d{4}-\d{2}-\d{2})")
LEGACY_OWNER_RE = re.compile(r"(?:담당|검수자)\s*[:：]\s*([^·|\n]+)")


@dataclass
class WikiDoc:
    path: str                     # posix path relative to the wiki root, e.g. "system_errors/E-1001_....md"
    category: str                 # top-level directory ("glossary" for root-level docs)
    title: str
    type: str
    source_status: str
    confidence: str
    body: str                     # markdown with the frontmatter stripped
    tags: list[str] = field(default_factory=list)
    sources: list[str] = field(default_factory=list)
    related: list[str] = field(default_factory=list)   # wikilink targets, as written
    updated: str | None = None
    owner: str | None = None
    generated: bool = False       # written by the doc generator — hand edits are lost on regen
    has_frontmatter: bool = False
    raw_frontmatter: dict = field(default_factory=dict)

    @property
    def slug(self) -> str:
        """Path without the .md suffix — what a [[wikilink]] points at."""
        return self.path[:-3] if self.path.endswith(".md") else self.path


def _as_list(value) -> list[str]:
    if value is None:
        return []
    if isinstance(value, str):
        return [value.strip()] if value.strip() else []
    return [str(v).strip() for v in value if str(v).strip()]


def _as_date_string(value) -> str | None:
    """Normalizes a frontmatter date to plain YYYY-MM-DD, or None.

    `updated` means "when this doc was last revised", and knowledge_ops
    subtracts it from a naive utcnow() to age the doc. Obsidian Web Clipper
    writes a timezone-aware timestamp (`2026-08-30T19:56:51+09:00`), which YAML
    hands back as an aware datetime — subtracting that raises TypeError and
    500s the whole doc-health report. Anything unparseable becomes None so the
    caller falls back to file mtime rather than failing.
    """
    if isinstance(value, datetime):
        return value.date().isoformat()
    if isinstance(value, date):
        return value.isoformat()
    if not value:
        return None
    text = str(value).strip()
    try:
        return datetime.fromisoformat(text.replace("Z", "+00:00")).date().isoformat()
    except ValueError:
        return text[:10] if re.fullmatch(r"\d{4}-\d{2}-\d{2}", text[:10]) else None


def _first_heading(body: str) -> str:
    for line in body.splitlines():
        if line.startswith("# "):
            return line[2:].strip()
    return ""


def split_frontmatter(text: str) -> tuple[dict, str]:
    """Returns (frontmatter dict, body). Empty dict when there is none."""
    m = FRONTMATTER_RE.match(text)
    if not m:
        return {}, text
    try:
        data = yaml.safe_load(m.group(1)) or {}
    except yaml.YAMLError:
        # Malformed YAML must not sink the whole index build — wiki lint
        # reports it as a missing-frontmatter doc instead.
        return {}, text[m.end():]
    return (data if isinstance(data, dict) else {}), text[m.end():]


def extract_wikilinks(body: str) -> list[str]:
    """[[a/b]] and [[a/b|label]] -> ["a/b"], in order, de-duplicated."""
    seen, out = set(), []
    for target, _label in WIKILINK_RE.findall(body):
        t = target.strip()
        if t and t not in seen:
            seen.add(t)
            out.append(t)
    return out


def parse_document(path: Path, root: Path) -> WikiDoc:
    return parse_text(path.read_text(encoding="utf-8"), path.relative_to(root).as_posix())


def parse_text(text: str, rel: str) -> WikiDoc:
    """Parses markdown that is not (yet) a file — the draft editor validates an
    unsaved doc through exactly this path, so what passes review is what lint
    would have accepted on disk."""
    fm, body = split_frontmatter(text)
    parts = rel.split("/")
    category = parts[-2] if len(parts) > 1 else "glossary"

    d_type, d_status, d_conf = schema.defaults_for(category)
    legacy_head = "\n".join(body.splitlines()[:6])
    legacy_date = LEGACY_DATE_RE.search(legacy_head)
    legacy_owner = LEGACY_OWNER_RE.search(legacy_head)

    updated = _as_date_string(fm.get("updated")) or _as_date_string(fm.get("created"))

    return WikiDoc(
        path=rel,
        category=category,
        title=str(fm.get("title") or _first_heading(body) or parts[-1].removesuffix(".md")),
        type=str(fm.get("type") or d_type),
        source_status=str(fm.get("source_status") or d_status),
        confidence=str(fm.get("confidence") or d_conf),
        body=body.strip(),
        tags=_as_list(fm.get("tags")),
        sources=_as_list(fm.get("sources")),
        related=extract_wikilinks(body) or _as_list(fm.get("related")),
        updated=updated or (legacy_date.group(1) if legacy_date else None),
        owner=str(fm.get("owner")) if fm.get("owner") else (legacy_owner.group(1).strip() if legacy_owner else None),
        generated=bool(fm.get("generated")) or category in schema.GENERATED_CATEGORIES,
        has_frontmatter=bool(fm),
        raw_frontmatter=fm,
    )


def render_frontmatter(**fields) -> str:
    """Serializes a doc header. Ordered for readability, not alphabetically."""
    order = ("title", "type", "category", "created", "updated", "owner",
             "tags", "sources", "source_status", "confidence", "generated")
    data = {k: fields[k] for k in order if fields.get(k) not in (None, "", [], {})}
    body = yaml.safe_dump(data, allow_unicode=True, sort_keys=False, default_flow_style=False)
    return f"---\n{body}---\n"
