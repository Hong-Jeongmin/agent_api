"""Knowledge operations: find gaps the wiki doesn't cover and docs that are
aging or dead weight — proactively, without waiting for a 👎.

Gap signals (per domain-QA turn): zero retrieval hits, low top similarity,
the planner asking for clarification, or a 👎 tagged no_source/irrelevant.
Doc health: retrieval counts and 👎 co-occurrence from artifact previews,
revision date parsed from the doc's own header line, file mtime."""

from __future__ import annotations

import json
from collections import defaultdict
from datetime import datetime, timedelta

from sqlalchemy.orm import Session

from backend.app.core.config import get_settings
from backend.app.core.db import Artifact, Message, MessageFeedback, Run, Thread

from backend.app.wiki.repository import load_wiki


def _knowledge_runs_by_turn(session: Session, turn_ids: list[str]) -> dict[str, list[dict]]:
    """turn_id -> retrieved preview entries ({source, similarity, ...})."""
    if not turn_ids:
        return {}
    runs = session.query(Run).filter(Run.turn_id.in_(turn_ids), Run.name == "knowledge.search").all()
    run_turn = {r.id: r.turn_id for r in runs}
    out: dict[str, list[dict]] = defaultdict(list)
    if not run_turn:
        return out
    for a in session.query(Artifact).filter(Artifact.run_id.in_(list(run_turn))).all():
        out[run_turn[a.run_id]].extend(json.loads(a.preview_json or "[]"))
    # turns whose knowledge.search ran but produced no artifact (0 hits) still need a key
    for r in runs:
        out.setdefault(r.turn_id, [])
    return out


def knowledge_gaps(session: Session, days: int = 30, limit: int = 100) -> dict:
    s = get_settings()
    since = datetime.utcnow() - timedelta(days=days)
    answers = (session.query(Message).join(Thread, Thread.id == Message.thread_id)
               .filter(Message.role == "assistant", Message.created_at >= since, Thread.kind != "eval",
                       Message.intent.in_(("domain_qa", "clarify")))
               .order_by(Message.created_at.desc()).all())
    if not answers:
        return {"window_days": days, "count": 0, "gaps": [], "summary": {}}

    turn_ids = [m.turn_id for m in answers if m.turn_id]
    retrieved = _knowledge_runs_by_turn(session, turn_ids)
    questions = {m.turn_id: m.content for m in session.query(Message)
                 .filter(Message.role == "user", Message.turn_id.in_(turn_ids)).all()}
    downs = {f.message_id: f for f in session.query(MessageFeedback)
             .filter(MessageFeedback.message_id.in_([m.id for m in answers]), MessageFeedback.rating == "down").all()}

    gaps: list[dict] = []
    for m in answers:
        hits = retrieved.get(m.turn_id)
        # artifacts written before similarity was persisted have no "similarity"
        # key — treat those as unknown rather than flagging them as low
        sims = [h["similarity"] for h in (hits or []) if "similarity" in h]
        top: float | None = max(sims) if sims else None
        reasons: list[str] = []
        if m.intent == "clarify":
            reasons.append("clarify")
        elif hits is not None and len(hits) == 0:
            reasons.append("no_hits")
        elif top is not None and top < s.rag_low_similarity:
            reasons.append("low_similarity")
        fb = downs.get(m.id)
        if fb and fb.reason in ("no_source", "irrelevant", "incorrect"):
            reasons.append(f"thumbs_down:{fb.reason}")
        if not reasons:
            continue
        gaps.append({
            "message_id": m.id, "turn_id": m.turn_id, "asked_at": m.created_at.isoformat(),
            "question": questions.get(m.turn_id, ""), "intent": m.intent, "reasons": reasons,
            "top_similarity": round(top, 4) if top is not None else None,
            "top_source": (max(hits, key=lambda h: h.get("similarity", 0.0)).get("source") if hits else None),
            "feedback_comment": fb.comment if fb else "",
        })

    summary: dict[str, int] = defaultdict(int)
    for g in gaps:
        for r in g["reasons"]:
            summary[r.split(":")[0]] += 1
    return {"window_days": days, "count": len(gaps), "gaps": gaps[:limit], "summary": dict(summary),
            "low_similarity_threshold": s.rag_low_similarity, "domain_qa_turns": len(answers)}


def _doc_meta(doc) -> tuple[str, str | None]:
    """Owner/revision come from the wiki frontmatter, with the parser falling
    back to the legacy "> ... 담당: ..." line for docs that predate it."""
    return (doc.owner or ""), doc.updated


def docs_health(session: Session, days: int = 30) -> dict:
    s = get_settings()
    wiki = s.knowledge_wiki_dir
    since = datetime.utcnow() - timedelta(days=days)

    # retrieval + 👎 co-occurrence per source, from knowledge.search artifacts in the window
    runs = (session.query(Run).join(Thread, Thread.id == Run.thread_id)
            .filter(Run.name == "knowledge.search", Run.started_at >= since, Thread.kind != "eval").all())
    run_turn = {r.id: r.turn_id for r in runs}
    retrieval_count: dict[str, int] = defaultdict(int)
    last_retrieved: dict[str, datetime] = {}
    turns_by_source: dict[str, set[str]] = defaultdict(set)
    if run_turn:
        for a in session.query(Artifact).filter(Artifact.run_id.in_(list(run_turn))).all():
            for p in json.loads(a.preview_json or "[]"):
                src = p.get("source", "")
                retrieval_count[src] += 1
                turns_by_source[src].add(run_turn[a.run_id])
                if src not in last_retrieved or a.created_at > last_retrieved[src]:
                    last_retrieved[src] = a.created_at
    down_turns = {m.turn_id for m in session.query(Message).join(MessageFeedback, MessageFeedback.message_id == Message.id)
                  .filter(MessageFeedback.rating == "down", MessageFeedback.created_at >= since).all()}

    docs: list[dict] = []
    now = datetime.utcnow()
    # load_wiki (not rglob) so the generated index.md is not counted as a
    # knowledge doc — it would show up permanently unused and unowned.
    for doc in sorted(load_wiki(wiki).docs.values(), key=lambda d: d.path):
        rel, path = doc.path, wiki / doc.path
        text = path.read_text(encoding="utf-8", errors="ignore")
        owner, revised = _doc_meta(doc)
        mtime = datetime.utcfromtimestamp(path.stat().st_mtime)
        revised_dt = datetime.fromisoformat(revised) if revised else mtime
        n_ret = retrieval_count.get(rel, 0)
        n_down = len(turns_by_source.get(rel, set()) & down_turns)
        flags: list[str] = []
        if n_ret == 0:
            flags.append("unused")
        if (now - revised_dt).days > s.knowledge_stale_days:
            flags.append("stale")
        if n_ret >= 3 and n_down / n_ret >= 0.3:
            flags.append("high_down_rate")
        if not owner:
            flags.append("no_owner")
        if not doc.has_frontmatter:
            flags.append("no_frontmatter")
        docs.append({
            "source": rel, "category": doc.category,
            "doc_type": doc.type, "confidence": doc.confidence, "source_status": doc.source_status,
            "size_chars": len(text), "owner": owner, "revised_at": revised_dt.date().isoformat(),
            "file_modified_at": mtime.isoformat(), "retrievals": n_ret,
            "last_retrieved_at": last_retrieved[rel].isoformat() if rel in last_retrieved else None,
            "down_turns": n_down, "flags": flags,
        })

    docs.sort(key=lambda d: (-len(d["flags"]), -d["down_turns"], d["retrievals"]))
    counts = defaultdict(int)
    for d in docs:
        for f in d["flags"]:
            counts[f] += 1
    return {"window_days": days, "doc_count": len(docs), "flag_counts": dict(counts), "docs": docs,
            "thresholds": {"stale_days": s.knowledge_stale_days, "unused_days": days}}
