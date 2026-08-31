from datetime import datetime, timedelta

from backend.app.api import routes_metrics as mx
from backend.app.core.db import GoldenDatasetEntry, Message, MessageFeedback


def _answer(session, thread, intent, days_ago, rating=None, reason=""):
    when = datetime.utcnow() - timedelta(days=days_ago)
    m = Message(thread_id=thread.id, role="assistant", content="a", intent=intent, created_at=when)
    session.add(m)
    session.commit()
    if rating:
        session.add(MessageFeedback(message_id=m.id, thread_id=thread.id, rating=rating, reason=reason, created_at=when))
        session.commit()
    return m


def test_weekly_metrics_buckets_satisfaction_coverage_and_reasons(session, thread):
    # this week: 4 answers, 3 rated (2 up, 1 down/incorrect)
    _answer(session, thread, "domain_qa", 0, "up")
    _answer(session, thread, "domain_qa", 0, "up")
    _answer(session, thread, "yield_analysis", 0, "down", "incorrect")
    _answer(session, thread, "yield_analysis", 0)
    # two weeks ago: 1 answer, 1 down
    _answer(session, thread, "domain_qa", 14, "down", "no_source")
    session.add(GoldenDatasetEntry(source_message_id="x", thread_id=thread.id, user_question="q", bad_answer="b", status="draft"))
    session.commit()

    data = mx.weekly_metrics(weeks=4, db=session)
    this_week = data["weeks"][-1]
    assert this_week["answers"] == 4 and this_week["rated"] == 3
    assert this_week["up"] == 2 and this_week["down"] == 1
    assert this_week["satisfaction_pct"] == 66.7
    assert this_week["coverage_pct"] == 75.0
    assert this_week["down_reasons"] == {"incorrect": 1}
    assert this_week["by_intent"]["domain_qa"]["up"] == 2
    # rolling window includes the older 👎 → 2/(2+2)
    assert this_week["rolling_4w_satisfaction_pct"] == 50.0
    assert data["golden_dataset"]["draft"] == 1


def test_weekly_metrics_handles_weeks_without_feedback(session, thread):
    _answer(session, thread, "domain_qa", 0)
    data = mx.weekly_metrics(weeks=2, db=session)
    wk = data["weeks"][-1]
    assert wk["satisfaction_pct"] is None and wk["coverage_pct"] == 0.0
