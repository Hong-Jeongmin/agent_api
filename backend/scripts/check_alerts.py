"""Evaluate alert thresholds and post firing alerts to ALERT_WEBHOOK_URL
(Slack/Teams incoming-webhook style JSON {"text": ...}). Schedule every 15–60
minutes:

  .\\.venv\\Scripts\\python.exe -m backend.scripts.check_alerts

Exit code 2 when critical alerts fire, 1 for warnings, 0 when quiet — usable
as a health probe even without a webhook."""

import backend.app.core.bootstrap  # noqa: F401,E402  (must run before numpy/pandas import)

import json
import sys
import urllib.request

from backend.app.core.config import get_settings
from backend.app.core.db import get_session, init_db
from backend.app.quality.ops_metrics import active_alerts


def post_webhook(url: str, text: str) -> None:
    req = urllib.request.Request(url, data=json.dumps({"text": text}).encode("utf-8"),
                                 headers={"Content-Type": "application/json"}, method="POST")
    with urllib.request.urlopen(req, timeout=10) as resp:  # noqa: S310 - operator-configured URL
        resp.read()


def main() -> int:
    init_db()
    session = get_session()
    try:
        alerts = active_alerts(session)
    finally:
        session.close()
    if not alerts:
        print("no alerts")
        return 0
    lines = [f"[{a.severity.upper()}] {a.code}: {a.message}" for a in alerts]
    text = "WATI (WT AI Orchestrator) — 챗봇 운영 알림\n" + "\n".join(lines)
    print(text)
    url = get_settings().alert_webhook_url
    if url:
        post_webhook(url, text)
    return 2 if any(a.severity == "critical" for a in alerts) else 1


if __name__ == "__main__":
    sys.exit(main())
