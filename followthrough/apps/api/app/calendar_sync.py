"""Durable provider-specific Calendar sync. Never changes Trello task.sync_state.

Unknown writes stop at reconciliation. Calendar adapter's deterministic GET/upsert
owns collision checks; this consumer never blindly replays an uncertain POST.
"""

from datetime import timedelta

from fastapi import HTTPException
from sqlalchemy import select

from app.db import ExternalMapping, IntegrationConnection, Outbox, SessionLocal, Task, now, uid

PROVIDER = "google_calendar"


def enqueue_project(db, connection):
    result = {"queued": 0, "skipped_no_due": 0, "review_required": 0}
    config = connection.config
    if (
        connection.provider != PROVIDER
        or connection.status != "connected"
        or not config.get("write_authorized")
        or not config.get("project_id")
        or not config.get("calendar_id")
    ):
        return result
    # ponytail: existing ledger destination VARCHAR120; widen schema before longer Calendar IDs.
    if not isinstance(config["calendar_id"], str) or len(config["calendar_id"]) > 120:
        raise HTTPException(422, "CALENDAR_DESTINATION_TOO_LONG")
    # Caller commits task-independent scheduling atomically; scan is bounded, not a full export.
    db.scalar(
        select(IntegrationConnection)
        .where(
            IntegrationConnection.id == connection.id,
            IntegrationConnection.workspace_id == connection.workspace_id,
        )
        .with_for_update()
    )
    tasks = list(
        db.scalars(
            select(Task)
            .where(
                Task.workspace_id == connection.workspace_id,
                Task.project_id == config["project_id"],
            )
            .order_by(Task.updated_at.desc(), Task.id)
            .limit(100)
        )
    )
    for task in tasks:
        key = f"{task.id}:{task.version}:{PROVIDER}:{config['calendar_id']}:UPSERT"
        if db.scalar(select(Outbox).where(Outbox.operation_key == key)):
            continue
        mapping = db.scalar(
            select(ExternalMapping).where(
                ExternalMapping.workspace_id == task.workspace_id,
                ExternalMapping.task_id == task.id,
                ExternalMapping.provider == PROVIDER,
                ExternalMapping.destination == config["calendar_id"],
            )
        )
        if not task.due_date and mapping is None:
            result["skipped_no_due"] += 1
            continue
        review = not task.due_date
        db.add(
            Outbox(
                operation_key=key,
                workspace_id=task.workspace_id,
                task_id=task.id,
                version=task.version,
                provider=PROVIDER,
                destination=config["calendar_id"],
                operation="UPSERT",
                state="failed" if review else "pending",
                error="DUE_DATE_REMOVED_REVIEW_REQUIRED" if review else None,
            )
        )
        result["review_required" if review else "queued"] += 1
    db.flush()
    return result


async def _client(connection):
    from app.calendar_routes import get_calendar_client

    return await get_calendar_client(connection)


async def run_once(session_factory=SessionLocal, client_factory=None):
    from followthrough_connectors.google_calendar import (
        CalendarConflict,
        CalendarError,
        CalendarRateLimited,
    )

    client_factory = client_factory or _client
    with session_factory() as db:
        stale = db.scalars(
            select(Outbox)
            .where(
                Outbox.provider == PROVIDER, Outbox.state == "running", Outbox.lease_until < now()
            )
            .with_for_update(skip_locked=True)
        ).all()
        for row in stale:
            row.state, row.error, row.lease_token = (
                "reconciliation",
                "WRITE_LEASE_EXPIRED_OUTCOME_UNKNOWN",
                None,
            )
        db.commit()
        connections = db.scalars(
            select(IntegrationConnection)
            .where(
                IntegrationConnection.provider == PROVIDER,
                IntegrationConnection.status == "connected",
            )
            .order_by(IntegrationConnection.id)
        ).all()
        selected = None
        connection_copy = None
        for connection in connections:
            config = connection.config
            if (
                not config.get("write_authorized")
                or not isinstance(config.get("calendar_id"), str)
                or not 1 <= len(config["calendar_id"]) <= 120
            ):
                continue
            row = db.scalar(
                select(Outbox)
                .where(
                    Outbox.provider == PROVIDER,
                    Outbox.workspace_id == connection.workspace_id,
                    Outbox.destination == config["calendar_id"],
                    Outbox.state.in_(["pending", "retry"]),
                    Outbox.next_run <= now(),
                    Outbox.attempts < 3,
                )
                .order_by(Outbox.next_run, Outbox.id)
                .with_for_update(skip_locked=True)
                .limit(1)
            )
            if row is None:
                continue
            task = db.scalar(
                select(Task)
                .where(Task.id == row.task_id, Task.workspace_id == row.workspace_id)
                .with_for_update()
            )
            if task is None or task.project_id != config.get("project_id"):
                row.state, row.error = "failed", "CALENDAR_SCOPE_INVALID"
                db.commit()
                return True
            prior = db.scalars(
                select(Outbox).where(
                    Outbox.provider == PROVIDER,
                    Outbox.task_id == task.id,
                    Outbox.destination == row.destination,
                    Outbox.id != row.id,
                    Outbox.state.in_(["running", "reconciliation"]),
                )
            ).all()
            if any(value.state == "reconciliation" for value in prior):
                row.state, row.error = "reconciliation", "PRIOR_CALENDAR_WRITE_UNRESOLVED"
                db.commit()
                return True
            if prior:
                db.rollback()
                continue
            if not task.due_date:
                row.state, row.error = "failed", "DUE_DATE_REMOVED_REVIEW_REQUIRED"
                db.commit()
                return True
            mapping = db.scalar(
                select(ExternalMapping).where(
                    ExternalMapping.workspace_id == task.workspace_id,
                    ExternalMapping.task_id == task.id,
                    ExternalMapping.provider == PROVIDER,
                    ExternalMapping.destination == row.destination,
                )
            )
            if mapping and mapping.last_synced_version >= row.version:
                row.state, row.error = "synced", None
                db.commit()
                return True
            if task.version != row.version:
                row.state, row.error = "superseded", "NEWER_CANONICAL_VERSION_AVAILABLE"
                db.commit()
                return True
            snapshot = {
                "id": task.id,
                "title": task.title,
                "due_date": task.due_date,
                "status": task.status,
                "version": task.version,
            }
            if mapping:
                snapshot["expected_remote_revision"] = mapping.remote_revision
            selected = {
                "out_id": row.id,
                "task_id": task.id,
                "workspace_id": task.workspace_id,
                "destination": row.destination,
                "version": row.version,
                "operation_key": row.operation_key,
                "lease_token": uid(),
                "snapshot": snapshot,
            }
            row.state, row.lease_token, row.lease_until = (
                "running",
                selected["lease_token"],
                now() + timedelta(seconds=90),
            )
            row.attempts += 1
            db.expunge(connection)
            connection_copy = connection
            db.commit()  # Durable intent before any token refresh/provider write.
            break
        if selected is None:
            return bool(stale)
    client, result, delay = None, None, 0
    state, error = "synced", None
    try:
        client = await client_factory(connection_copy)
        if client is None:
            state, error = "failed", "CALENDAR_SETUP_REQUIRED"
        else:
            result = await client.upsert(selected["snapshot"], selected["operation_key"])
            external_id = result.get("external_id") or result.get("id")
            etag = result.get("remote_revision") or result.get("etag")
            if (
                not isinstance(external_id, str)
                or not external_id
                or not isinstance(etag, str)
                or not etag
            ):
                raise ValueError("UNCONFIRMED_REMOTE_RESULT")
    except CalendarRateLimited as exc:
        state, error, delay = "retry", "CALENDAR_RATE_LIMITED", min(max(1, exc.retry_after), 3600)
    except CalendarConflict:
        state, error = "failed", "CALENDAR_REMOTE_CONFLICT_REVIEW_REQUIRED"
    except CalendarError:
        state, error = "reconciliation", "CALENDAR_WRITE_OUTCOME_UNKNOWN"
    except Exception:
        state, error = "reconciliation", "CALENDAR_WRITE_OUTCOME_UNKNOWN"
    finally:
        if client is not None:
            try:
                await client.aclose()
            except Exception:
                pass
    with session_factory() as db:
        row = db.scalar(
            select(Outbox)
            .where(
                Outbox.id == selected["out_id"],
                Outbox.state == "running",
                Outbox.lease_token == selected["lease_token"],
            )
            .with_for_update()
        )
        if row is None:
            return True
        if state == "synced" and result is not None:
            mapping = db.scalar(
                select(ExternalMapping).where(
                    ExternalMapping.workspace_id == selected["workspace_id"],
                    ExternalMapping.task_id == selected["task_id"],
                    ExternalMapping.provider == PROVIDER,
                    ExternalMapping.destination == selected["destination"],
                )
            )
            if mapping is None:
                mapping = ExternalMapping(
                    workspace_id=selected["workspace_id"],
                    task_id=selected["task_id"],
                    provider=PROVIDER,
                    destination=selected["destination"],
                    external_id=external_id,
                    external_url=result.get("external_url") or result.get("htmlLink") or "",
                )
                db.add(mapping)
            mapping.last_synced_version = selected["version"]
            mapping.remote_revision = etag
            mapping.remote_description = result.get("remote_description")
        row.state, row.error, row.lease_until, row.lease_token = (
            "failed" if state == "retry" and row.attempts >= 3 else state,
            error,
            None,
            None,
        )
        row.next_run = now() + timedelta(seconds=delay)
        db.commit()
    return True
