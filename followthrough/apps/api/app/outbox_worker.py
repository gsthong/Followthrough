"""Durable Trello sink. Commit in-flight before writes; crash becomes reconciliation."""

import asyncio
import os
from datetime import timedelta

from sqlalchemy import select

from app.db import ExternalMapping, IntegrationConnection, Outbox, SessionLocal, Task, now, uid


def adapter_for(connection):
    from followthrough_connectors.trello import TrelloAdapter, TrelloConfig

    config = connection.config
    if connection.status != "connected" or not config.get("write_authorized"):
        return None
    key, token = os.getenv("TRELLO_API_KEY"), os.getenv("TRELLO_TOKEN")
    if not key or not token:
        return None
    return TrelloAdapter(
        TrelloConfig(
            api_key=key,
            token=token,
            board_id=config["board_id"],
            list_id=config["list_id"],
            done_list_id=config.get("done_list_id"),
            write_authorized=True,
            timezone=config.get("timezone", "Asia/Ho_Chi_Minh"),
        )
    )


async def run_once():
    from followthrough_connectors.trello import (
        ConnectorError,
        RateLimited,
        ReconciliationRequired,
        RemoteConflict,
    )

    with SessionLocal() as db:
        # A dead worker might have completed the remote POST. Never treat expired writes as new.
        stale = db.scalars(
            select(Outbox)
            .where(Outbox.state == "running", Outbox.lease_until < now())
            .with_for_update(skip_locked=True)
        ).all()
        for row in stale:
            row.state, row.error = "reconciliation", "WRITE_LEASE_EXPIRED_OUTCOME_UNKNOWN"
            task = db.get(Task, row.task_id)
            if task:
                task.sync_state = "reconciliation"
        db.commit()
        connections = db.scalars(
            select(IntegrationConnection)
            .where(
                IntegrationConnection.provider == "trello",
                IntegrationConnection.status == "connected",
            )
            .order_by(IntegrationConnection.id)
        ).all()
        selected = None
        adapter = None
        for connection in connections:
            if not connection.config.get("write_authorized"):
                continue
            # Avoid locking joined task rows with SKIP LOCKED: lock canonical task separately.
            out = db.scalar(
                select(Outbox)
                .where(
                    Outbox.workspace_id == connection.workspace_id,
                    Outbox.provider == "trello",
                    Outbox.destination == connection.config.get("list_id"),
                    Outbox.state.in_(["pending", "retry"]),
                    Outbox.attempts < 3,
                    Outbox.next_run <= now(),
                )
                .order_by(Outbox.next_run)
                .with_for_update(skip_locked=True)
                .limit(1)
            )
            if out is None:
                continue
            task = db.scalar(
                select(Task)
                .where(Task.id == out.task_id, Task.workspace_id == out.workspace_id)
                .with_for_update()
            )
            if task is None or task.project_id != connection.config.get("project_id"):
                out.state, out.error = "failed", "DESTINATION_SCOPE_INVALID"
                db.commit()
                return True
            blockers = db.scalars(
                select(Outbox).where(
                    Outbox.task_id == task.id,
                    Outbox.provider == "trello",
                    Outbox.id != out.id,
                    Outbox.state.in_(["running", "reconciliation"]),
                )
            ).all()
            if any(row.state == "reconciliation" for row in blockers):
                out.state, out.error = "reconciliation", "PRIOR_REMOTE_WRITE_UNRESOLVED"
                task.sync_state = "reconciliation"
                db.commit()
                return True
            if blockers:
                db.rollback()
                continue
            adapter = adapter_for(connection)
            if adapter is None:
                db.rollback()
                continue
            destination = connection.config["list_id"]
            mapping = db.scalar(
                select(ExternalMapping).where(
                    ExternalMapping.task_id == task.id,
                    ExternalMapping.workspace_id == task.workspace_id,
                    ExternalMapping.provider == "trello",
                    ExternalMapping.destination == destination,
                )
            )
            if mapping and mapping.last_synced_version >= out.version:
                out.state = "synced"
                db.commit()
                await adapter.aclose()
                return True
            snapshot = {
                "id": task.id,
                "title": task.title,
                "description": task.description,
                "due_date": task.due_date,
                "status": task.status,
                "version": task.version,
            }
            if mapping:
                snapshot["expected_remote_revision"] = mapping.remote_revision
                snapshot["expected_remote_description"] = mapping.remote_description
            selected = {
                "out_id": out.id,
                "task_id": task.id,
                "workspace_id": task.workspace_id,
                "destination": destination,
                "external_id": mapping.external_id if mapping else None,
                "operation_key": out.operation_key,
                "lease_token": uid(),
                "snapshot": snapshot,
            }
            out.state = "running"
            out.attempts += 1
            out.lease_token = selected["lease_token"]
            out.lease_until = now() + timedelta(seconds=60)
            db.commit()  # Must survive process death before/after remote side effect.
            break
        if selected is None:
            return False
    result = None
    state, error, delay = "synced", None, 0
    try:
        if selected["external_id"]:
            result = await adapter.update(
                selected["external_id"], selected["snapshot"], selected["operation_key"]
            )
        else:
            result = await adapter.create(selected["snapshot"], selected["operation_key"])
    except RateLimited as exc:
        state, error, delay = "retry", "TRELLO_RATE_LIMITED", min(exc.retry_after, 3600)
    except ReconciliationRequired:
        state, error = "reconciliation", "REMOTE_WRITE_OUTCOME_UNKNOWN"
    except RemoteConflict:
        state, error = "failed", "REMOTE_CONFLICT_REVIEW_REQUIRED"
    except ConnectorError:
        state, error = "failed", "TRELLO_REQUEST_FAILED"
    except Exception:
        # Unexpected failures after invoking transport cannot prove no side effect.
        state, error = "reconciliation", "REMOTE_WRITE_OUTCOME_UNKNOWN"
    finally:
        await adapter.aclose()
    with SessionLocal() as db:
        out = db.scalar(
            select(Outbox)
            .where(
                Outbox.id == selected["out_id"],
                Outbox.state == "running",
                Outbox.lease_token == selected["lease_token"],
            )
            .with_for_update()
        )
        if out is None:
            return True
        task = db.scalar(
            select(Task)
            .where(Task.id == selected["task_id"], Task.workspace_id == selected["workspace_id"])
            .with_for_update()
        )
        if result is not None:
            mapping = db.scalar(
                select(ExternalMapping).where(
                    ExternalMapping.task_id == task.id,
                    ExternalMapping.provider == "trello",
                    ExternalMapping.destination == selected["destination"],
                )
            )
            if mapping is None:
                mapping = ExternalMapping(
                    workspace_id=task.workspace_id,
                    task_id=task.id,
                    provider="trello",
                    destination=selected["destination"],
                    external_id=result["external_id"],
                    external_url=result["external_url"],
                )
                db.add(mapping)
            mapping.last_synced_version = selected["snapshot"]["version"]
            mapping.remote_revision = result.get("remote_revision")
            mapping.remote_description = result.get("remote_description")
        if state == "retry" and out.attempts >= 3:
            state = "failed"
        out.state, out.error, out.lease_until = state, error, None
        out.next_run = now() + timedelta(seconds=delay)
        task.sync_state = (
            "pending"
            if state == "retry"
            or (state == "synced" and task.version > selected["snapshot"]["version"])
            else state
        )
        db.commit()
    return True


def main():
    while True:
        try:
            worked = asyncio.run(run_once())
        except Exception:
            worked = False
        if not worked:
            import time

            time.sleep(1)


if __name__ == "__main__":
    main()
