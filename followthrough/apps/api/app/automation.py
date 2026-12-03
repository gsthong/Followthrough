"""Opt-in periodic pull and minimal Slack feedback; no new queue/schema.

Delivery is at-most-once after durable intent: process death may lose a notice,
never blindly resend a notice whose remote outcome is unknown.
"""

import asyncio
import json
import os
from datetime import UTC, datetime
from urllib.parse import urlencode, urlsplit

from sqlalchemy import select

from app import trello_routes
from app.db import (
    ChannelRoute,
    ExternalMapping,
    IntegrationConnection,
    Job,
    Person,
    Proposal,
    SessionLocal,
    SourceEvent,
    Task,
    Workspace,
    now,
)


def _due(config, field, stamp, interval=60):
    previous = config.get(field)
    if not previous:
        return True
    try:
        parsed = datetime.fromisoformat(previous)
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=UTC)
        return (stamp - parsed).total_seconds() >= interval
    except (TypeError, ValueError):
        return False  # Invalid persisted clock state needs operator correction.


def _interval(config):
    value = config.get("pull_interval_seconds", 60)
    if isinstance(value, bool) or not isinstance(value, int):
        return 60
    return max(60, value)


def _notify_interval(config, workspace):
    value = config.get("notify_cooldown_seconds")
    if not isinstance(value, bool) and isinstance(value, int):
        return max(5, min(3600, value))
    return 5 if getattr(workspace, "kind", None) == "showcase" else 60


def slack_client():
    from followthrough_connectors.slack import SlackClient

    token = os.getenv("SLACK_BOT_TOKEN")
    return SlackClient(token) if token else None


def _feedback(db, job, source):
    """IDs and current state only; never echo raw chats, titles or private URLs."""
    result = job.result or {}
    lines = []
    pending_proposal = None
    trello_url = None
    for model, key, label in (
        (Task, "task_ids", "Công việc"),
        (Proposal, "proposal_ids", "Đề xuất"),
    ):
        ids = result.get(key, [])
        if not isinstance(ids, list):
            continue
        for row_id in ids[:5]:
            if not isinstance(row_id, str):
                continue
            row = db.scalar(
                select(model).where(
                    model.id == row_id,
                    model.workspace_id == source.workspace_id,
                    model.project_id == source.project_id,
                )
            )
            if row:
                state = row.status
                lines.append(f"{label} {row.id}: {state}")
                if model is Proposal and state == "pending" and pending_proposal is None:
                    pending_proposal = row
                if model is Task and trello_url is None:
                    mapping = db.scalar(
                        select(ExternalMapping).where(
                            ExternalMapping.task_id == row.id,
                            ExternalMapping.workspace_id == source.workspace_id,
                            ExternalMapping.provider == "trello",
                        )
                    )
                    if mapping and mapping.external_url:
                        parsed_url = urlsplit(mapping.external_url)
                        if parsed_url.scheme == "https" and parsed_url.hostname == "trello.com":
                            trello_url = mapping.external_url
    if not lines:
        return None
    # Channel deep link; exact source identity stays in thread_ts and displayed source ID.
    team = source.data.get("slack_team_id")
    if not isinstance(team, str) or not team.isalnum():
        return None

    evidence_url = "https://slack.com/app_redirect?" + urlencode(
        {
            "team": team,
            "channel": source.channel_id,
        }
    )
    elements = [
        {
            "type": "button",
            "text": {"type": "plain_text", "text": "Nguồn bằng chứng"},
            "url": evidence_url,
        }
    ]
    if pending_proposal is not None:
        action_value = json.dumps(
            {
                "proposal_id": pending_proposal.id,
                "expected_version": pending_proposal.expected_version,
            },
            separators=(",", ":"),
        )
        if len(action_value) <= 2000:
            elements.extend(
                [
                    {
                        "type": "button",
                        "text": {"type": "plain_text", "text": "Duyệt"},
                        "style": "primary",
                        "action_id": "followthrough_accept",
                        "value": action_value,
                    },
                    {
                        "type": "button",
                        "text": {"type": "plain_text", "text": "Bỏ qua"},
                        "style": "danger",
                        "action_id": "followthrough_reject",
                        "value": action_value,
                    },
                ]
            )
    if trello_url and len(elements) < 5:
        elements.append(
            {
                "type": "button",
                "text": {"type": "plain_text", "text": "Mở Trello"},
                "url": trello_url,
            }
        )
    text = "FOLLOWTHROUGH đã xử lý nguồn; trạng thái hiện tại:\n" + "\n".join(lines)
    return {
        "channel": source.channel_id,
        "thread_ts": source.thread_id or source.source_object_id.rsplit(":", 1)[-1],
        "text": text,
        "unfurl_links": False,
        "unfurl_media": False,
        "blocks": [
            {"type": "section", "text": {"type": "plain_text", "text": text}},
            {"type": "actions", "elements": elements},
        ],
    }


async def run_once(factory=SessionLocal, now_fn=now):
    stamp = now_fn()
    if stamp.tzinfo is None:
        stamp = stamp.replace(tzinfo=UTC)
    counts = {"pulls": 0, "notifications": 0, "errors": 0}
    # Persist due reservation before await; failed reads retry only after interval.
    with factory() as db:
        ids = db.scalars(
            select(IntegrationConnection.id)
            .where(
                IntegrationConnection.provider == "trello",
                IntegrationConnection.status == "connected",
            )
            .order_by(IntegrationConnection.id)
            .limit(100)
        ).all()
    for connection_id in ids:
        with factory() as db:
            connection = db.scalar(
                select(IntegrationConnection)
                .where(IntegrationConnection.id == connection_id)
                .with_for_update(skip_locked=True)
            )
            if not connection or connection.config.get("auto_pull") is not True:
                continue
            config = connection.config
            if not config.get("done_list_id") or not _due(
                config, "last_pull_at", stamp, _interval(config)
            ):
                continue
            workspace = db.get(Workspace, connection.workspace_id)
            person = db.scalar(
                select(Person)
                .where(Person.workspace_id == connection.workspace_id, Person.role == "admin")
                .order_by(Person.id)
                .limit(1)
            )
            # Existing pull route resolves first connected Trello connection per tenant.
            first = db.scalar(
                select(IntegrationConnection).where(
                    IntegrationConnection.workspace_id == connection.workspace_id,
                    IntegrationConnection.provider == "trello",
                    IntegrationConnection.status == "connected",
                )
            )
            if not workspace or workspace.synthetic or not person or first.id != connection.id:
                continue
            connection.config = {**config, "last_pull_at": stamp.isoformat()}
            db.commit()
            try:
                await trello_routes.pull(context={"workspace": workspace, "person": person}, db=db)
                counts["pulls"] += 1
            except Exception:
                db.rollback()
                counts["errors"] += 1

    client = slack_client()
    if client is None:
        return counts
    # JSON status excludes sent/inflight/uncertain rows across process restarts.
    with factory() as db:
        job_ids = db.scalars(
            select(Job.id)
            .join(SourceEvent, Job.source_event_id == SourceEvent.id)
            .join(
                IntegrationConnection,
                (IntegrationConnection.workspace_id == Job.workspace_id)
                & (
                    IntegrationConnection.external_workspace_id
                    == SourceEvent.data["slack_team_id"].as_string()
                ),
            )
            .where(
                SourceEvent.provider == "slack",
                IntegrationConnection.provider == "slack",
                IntegrationConnection.status == "connected",
                IntegrationConnection.config["notify_results"].as_boolean().is_(True),
                Job.state == "succeeded",
                Job.result["notification_status"].as_string().is_(None),
            )
            .order_by(Job.id)
            .limit(200)
        ).all()
    for job_id in job_ids:
        with factory() as db:
            job = db.scalar(select(Job).where(Job.id == job_id).with_for_update(skip_locked=True))
            if not job or (job.result or {}).get("notification_status"):
                continue
            source = db.get(SourceEvent, job.source_event_id)
            if not source or source.provider != "slack" or source.workspace_id != job.workspace_id:
                continue
            workspace = db.get(Workspace, job.workspace_id)
            team = source.data.get("slack_team_id")
            connection = db.scalar(
                select(IntegrationConnection)
                .where(
                    IntegrationConnection.workspace_id == job.workspace_id,
                    IntegrationConnection.provider == "slack",
                    IntegrationConnection.external_workspace_id == team,
                    IntegrationConnection.status == "connected",
                )
                .with_for_update(skip_locked=True)
            )
            if (
                not connection
                or connection.config.get("notify_results") is not True
                or not workspace
                or (workspace.synthetic and not connection.config.get("socket_mode"))
            ):
                continue
            route = db.scalar(
                select(ChannelRoute).where(
                    ChannelRoute.workspace_id == job.workspace_id,
                    ChannelRoute.provider == "slack",
                    ChannelRoute.external_workspace_id == team,
                    ChannelRoute.channel_id == source.channel_id,
                    ChannelRoute.project_id == source.project_id,
                    ChannelRoute.enabled.is_(True),
                )
            )
            if not route or not _due(
                connection.config,
                "last_notification_at",
                stamp,
                _notify_interval(connection.config, workspace),
            ):
                continue
            payload = _feedback(db, job, source)
            if payload is None:
                job.result = {**(job.result or {}), "notification_status": "skipped"}
                db.commit()
                continue
            job.result = {
                **job.result,
                "notification_status": "inflight",
                "notification_intent_at": stamp.isoformat(),
            }
            connection.config = {**connection.config, "last_notification_at": stamp.isoformat()}
            db.commit()
        status = "sent"
        try:
            # Resolve official message permalink, never invent URL from message timestamps.
            from urllib.parse import urlsplit

            link = await client.call(
                "chat.getPermalink",
                {
                    "channel": payload["channel"],
                    "message_ts": source.source_object_id.rsplit(":", 1)[-1],
                },
            )
            permalink = link.get("permalink", "")
            parsed = urlsplit(permalink)
            if (
                parsed.scheme != "https"
                or not parsed.hostname
                or not parsed.hostname.endswith(".slack.com")
            ):
                raise ValueError("INVALID_SLACK_PERMALINK")
            payload["blocks"][1]["elements"][0]["url"] = permalink
            await client.call("chat.postMessage", payload)
            counts["notifications"] += 1
        except Exception:
            # Includes429: no automatic retry without a persisted bounded retry policy.
            status = "uncertain"
            counts["errors"] += 1
        with factory() as db:
            job = db.scalar(select(Job).where(Job.id == job_id).with_for_update())
            if job and (job.result or {}).get("notification_status") == "inflight":
                job.result = {**job.result, "notification_status": status}
                db.commit()
        break  # At most one message per worker tick; per-connection cap60s.
    return counts


async def _periodic_loop():
    while True:
        try:
            await run_once()
            from app.calendar_sync import enqueue_project
            from app.calendar_sync import run_once as calendar_once

            with SessionLocal() as db:
                for connection in db.scalars(
                    select(IntegrationConnection)
                    .where(
                        IntegrationConnection.provider == "google_calendar",
                        IntegrationConnection.status == "connected",
                    )
                    .limit(20)
                ):
                    enqueue_project(db, connection)
                db.commit()
            await calendar_once()
        except Exception:
            pass
        await asyncio.sleep(3)


async def _socket_loop():
    from app.integration_bridge import SlackBridge

    bridge = SlackBridge()
    while True:
        app_token = os.getenv("SLACK_APP_TOKEN", "").strip()
        bot_token = os.getenv("SLACK_BOT_TOKEN", "").strip()
        if not app_token or not bot_token:
            await asyncio.sleep(10)
            continue
        try:
            from app.slack_socket import run

            await asyncio.to_thread(run, app_token, bot_token, bridge)
        except Exception:
            await asyncio.sleep(3)


def main():
    async def runner():
        await asyncio.gather(_periodic_loop(), _socket_loop())

    asyncio.run(runner())


if __name__ == "__main__":
    main()
