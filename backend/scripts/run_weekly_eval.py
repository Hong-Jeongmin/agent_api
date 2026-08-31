"""Entry point for the weekly regression evaluation — run from cron / Windows
작업 스케줄러, e.g. every Monday 07:00:

  .\\.venv\\Scripts\\python.exe -m backend.scripts.run_weekly_eval

Uses the same DB/config as the server (reads .env for ANTHROPIC_API_KEY; falls
back to the heuristic judge without it). Exit code 1 if the run failed."""

import backend.app.core.bootstrap  # noqa: F401,E402  (must run before numpy/pandas import)

import sys

from backend.app.core.db import get_session, init_db
from backend.app.quality.evaluation import run_evaluation


def main() -> int:
    init_db()
    session = get_session()
    try:
        s = run_evaluation(session)
    finally:
        session.close()
    print(f"eval run {s.run_id}: n={s.n_entries} accuracy={s.accuracy_pct}% "
          f"retrieval_hit={s.retrieval_hit_rate_pct}% citation={s.citation_rate_pct}% judge={s.judge_model}")
    return 0 if s.n_entries else 1


if __name__ == "__main__":
    sys.exit(main())
