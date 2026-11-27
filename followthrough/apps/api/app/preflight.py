"""Read-only deployment preflight. No model calls, remote writes or secret output."""

import json
import os
from urllib.parse import urlsplit

from sqlalchemy import func, select, text

from app.config import settings
from app.db import Job, Outbox, SessionLocal


def inspect():
    report = {
        "database": False,
        "migrations": [],
        "llm_configured": settings.llm_configured,
        "llm_connectivity": "NOT_TESTED",
        "operator_secret_ready": len(settings.app_secret.get_secret_value()) >= 32,
        "slack_configured": bool(
            os.getenv("SLACK_SIGNING_SECRET") and os.getenv("SLACK_BOT_TOKEN")
        ),
        "trello_configured": bool(os.getenv("TRELLO_API_KEY") and os.getenv("TRELLO_TOKEN")),
        "external_integration_success": "NOT_TESTED",
        "public_https_configured": urlsplit(os.getenv("APP_BASE_URL", "")).scheme == "https",
        "public_reachability": "NOT_TESTED",
        "queue_counts": {},
        "external_requests_sent": 0,
    }
    try:
        with SessionLocal() as db:
            db.execute(text("SELECT 1"))
            report["migrations"] = list(
                db.execute(text("SELECT version FROM schema_migrations ORDER BY version")).scalars()
            )
            for name, model in (("jobs", Job), ("outbox", Outbox)):
                report["queue_counts"][name] = dict(
                    db.execute(select(model.state, func.count()).group_by(model.state)).all()
                )
            report["database"] = True
    except Exception:
        report["database_error"] = "DATABASE_OR_MIGRATION_UNAVAILABLE"
    report["local_prerequisites_ready"] = report["database"] and all(
        migration in report["migrations"]
        for migration in ["0001_initial", "0002_integrations", "0003_resource_binding"]
    )
    report["live_release_prerequisites_ready"] = all(
        report[key]
        for key in (
            "local_prerequisites_ready",
            "llm_configured",
            "operator_secret_ready",
            "public_https_configured",
        )
    )
    report["notice"] = (
        "Configuration presence is not successful model inference, verified Slack/Trello access or public deployment. No external request was made."
    )
    return report


def main():
    report = inspect()
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0 if report["local_prerequisites_ready"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
