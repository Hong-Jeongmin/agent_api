"""Weekly regression evaluation over the approved golden dataset.

For every approved/applied golden Q&A the evaluator (1) asks the bot the
question again in an isolated eval thread with the verified-answer cache
bypassed, so *generation* is what gets measured, (2) checks whether the
documents the expert marked as `expected_sources` were actually retrieved
(retrieval hit), and (3) grades the bot answer against the expert answer with
an LLM judge (factual agreement 0–2, citation correctness, missing points,
hallucinations). Without an API key a labelled TF-IDF heuristic judge is used
so the pipeline still runs offline.

Accuracy here is independent of user thumbs — it moves when the wiki, the
prompt, or the retriever changes, and it catches regressions."""

from __future__ import annotations

import json
import time
from dataclasses import dataclass
from datetime import datetime, timezone

from pydantic import BaseModel, Field
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity
from sqlalchemy.orm import Session

from backend.app.core.db import EvalResult, EvalRun, GoldenDatasetEntry, Message, Thread
from backend.app.core.provenance import retrieved_knowledge
from backend.app.core.versions import PROMPT_VERSION, current_model
from backend.app.llm.client import get_llm_client
from backend.app.orchestrator import service


class JudgeVerdict(BaseModel):
    factual_score: int = Field(description="0=틀리거나 상충, 1=일부만 일치/핵심 누락, 2=핵심 사실이 모두 일치")
    citation_correct: bool = Field(description="답변이 인용/언급한 출처가 기대 근거 문서와 맞는가")
    missing_points: list[str] = Field(default_factory=list, description="기준 답변에는 있는데 봇 답변에 빠진 핵심 사실")
    hallucinations: list[str] = Field(default_factory=list, description="봇 답변에만 있고 근거가 없는 주장/수치")
    rationale: str = ""


_JUDGE_SYSTEM = """당신은 반도체 Wafer Test 도메인 QA 챗봇의 답변을 채점하는 심사자입니다.
[기준 답변]은 도메인 전문가가 검증한 정답입니다. [봇 답변]을 기준 답변과 비교해 채점하세요.
- factual_score: 2=기준 답변의 핵심 사실(원인, 조치, 수치, 기준값)이 모두 맞게 포함 / 1=일부만 맞거나 핵심 누락 / 0=틀렸거나 상충
- 표현 차이, 길이, 어투는 점수에 반영하지 않습니다. 사실과 수치만 봅니다.
- hallucinations에는 봇 답변에만 있고 기준 답변·기대 근거 문서로 뒷받침되지 않는 구체적 주장(수치, 절차, 이름)을 적습니다.
- citation_correct: 봇 답변이 출처를 언급했다면 기대 근거 문서(파일명 또는 그 문서의 내용)와 맞는지, 언급하지 않았다면 false."""


def _sources_match(expected: list[str], retrieved: list[str]) -> bool:
    def norm(s: str) -> str:
        return s.replace("\\", "/").strip().lower().rsplit("/", 1)[-1].removesuffix(".md")
    exp = {norm(e) for e in expected if e.strip()}
    got = {norm(r) for r in retrieved}
    return bool(exp) and bool(exp & got)


def _heuristic_judge(bot_answer: str, reference: str, expected: list[str], retrieved: list[str]) -> JudgeVerdict:
    if not bot_answer.strip():
        return JudgeVerdict(factual_score=0, citation_correct=False, rationale="empty answer (heuristic)")
    vec = TfidfVectorizer(analyzer="char_wb", ngram_range=(2, 4))
    m = vec.fit_transform([reference, bot_answer])
    sim = float(cosine_similarity(m[0], m[1])[0][0])
    score = 2 if sim >= 0.6 else 1 if sim >= 0.35 else 0
    cites = any(e.rsplit("/", 1)[-1].removesuffix(".md").lower() in bot_answer.lower() for e in expected if e.strip())
    return JudgeVerdict(factual_score=score, citation_correct=cites or _sources_match(expected, retrieved),
                        rationale=f"heuristic: char n-gram similarity to reference = {sim:.2f}")


def _llm_judge(llm, question: str, reference: str, bot_answer: str, expected: list[str]) -> JudgeVerdict:
    user = (f"[질문]\n{question}\n\n[기준 답변 — 전문가 검증]\n{reference}\n\n[봇 답변]\n{bot_answer}\n\n"
            f"[기대 근거 문서]\n{', '.join(expected) or '(미지정)'}")
    verdict: JudgeVerdict = llm.parse(system=_JUDGE_SYSTEM, user=user, output_format=JudgeVerdict)
    verdict.factual_score = max(0, min(2, int(verdict.factual_score)))
    return verdict


@dataclass
class EvalSummary:
    run_id: str
    n_entries: int
    accuracy_pct: float | None
    retrieval_hit_rate_pct: float | None
    citation_rate_pct: float | None
    judge_model: str


def _week_key(d: datetime) -> str:
    iso = d.isocalendar()
    return f"{iso[0]}-W{iso[1]:02d}"


def run_evaluation(session: Session, *, max_entries: int | None = None, intents: list[str] | None = None) -> EvalSummary:
    llm = get_llm_client()
    use_llm_judge = hasattr(llm, "parse")
    judge_model = getattr(llm, "_model", "claude") if use_llm_judge else "heuristic-tfidf"

    q = (session.query(GoldenDatasetEntry)
         .filter(GoldenDatasetEntry.status.in_(("approved", "applied")), GoldenDatasetEntry.corrected_answer != "")
         .order_by(GoldenDatasetEntry.created_at))
    entries = q.all()
    if max_entries:
        entries = entries[:max_entries]

    run = EvalRun(week=_week_key(datetime.now(timezone.utc)), judge_model=judge_model, n_entries=len(entries),
                  model=current_model(), prompt_version=PROMPT_VERSION)
    session.add(run)
    session.commit()

    thread = Thread(title=f"[eval] {run.week} · {run.id}", kind="eval")
    session.add(thread)
    session.commit()

    scores: list[int] = []
    hits: list[bool] = []
    cites: list[bool] = []
    try:
        for entry in entries:
            expected = [s.strip() for s in (entry.expected_sources or "").split(",") if s.strip()]
            t0 = time.perf_counter()
            result = EvalResult(run_id=run.id, entry_id=entry.id, thread_id=thread.id, question=entry.user_question,
                                reference_answer=entry.corrected_answer, expected_sources=entry.expected_sources or "")
            try:
                turn = service.start_turn(session, thread.id, entry.user_question, eval_mode=True)
                answer = turn.get("answer", "") if turn.get("status") == "completed" else f"[{turn.get('status')}]"
                answer_msg = session.query(Message).filter(Message.turn_id == turn["turn_id"], Message.role == "assistant").first()
                retrieved = retrieved_knowledge(session, turn["turn_id"])
                retrieved_sources = [r["source"] for r in retrieved]
                if intents and answer_msg and answer_msg.intent not in intents:
                    session.delete(result)
                    continue
                verdict = (_llm_judge(llm, entry.user_question, entry.corrected_answer, answer, expected)
                           if use_llm_judge else _heuristic_judge(answer, entry.corrected_answer, expected, retrieved_sources))
                result.turn_id = turn["turn_id"]
                result.intent = answer_msg.intent if answer_msg else ""
                result.bot_answer = answer
                result.factual_score = verdict.factual_score
                result.citation_correct = bool(verdict.citation_correct)
                result.retrieval_hit = _sources_match(expected, retrieved_sources)
                result.retrieved_sources_json = json.dumps(retrieved_sources, ensure_ascii=False)
                result.missing_points_json = json.dumps(verdict.missing_points, ensure_ascii=False)
                result.hallucinations_json = json.dumps(verdict.hallucinations, ensure_ascii=False)
                result.judge_rationale = verdict.rationale
            except Exception as exc:  # noqa: BLE001 - one bad entry must not abort the run
                result.error = f"{type(exc).__name__}: {exc}"[:500]
                result.factual_score = 0
            result.duration_ms = (time.perf_counter() - t0) * 1000
            session.add(result)
            session.commit()
            if not result.error:
                scores.append(result.factual_score)
                hits.append(result.retrieval_hit)
                cites.append(result.citation_correct)

        run.status = "completed"
    except Exception as exc:  # noqa: BLE001
        run.status = "failed"
        run.notes = f"{type(exc).__name__}: {exc}"[:500]
    finally:
        run.n_entries = len(scores) + (len(entries) - len(scores) if run.status == "completed" else 0)
        run.accuracy_pct = round(sum(scores) / (2 * len(scores)) * 100, 1) if scores else None
        run.retrieval_hit_rate_pct = round(sum(hits) / len(hits) * 100, 1) if hits else None
        run.citation_rate_pct = round(sum(cites) / len(cites) * 100, 1) if cites else None
        run.finished_at = datetime.now(timezone.utc)
        session.commit()

    return EvalSummary(run_id=run.id, n_entries=run.n_entries, accuracy_pct=run.accuracy_pct,
                       retrieval_hit_rate_pct=run.retrieval_hit_rate_pct, citation_rate_pct=run.citation_rate_pct,
                       judge_model=judge_model)
