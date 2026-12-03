"""SQLite durable Calendar queue with fake transport, no real OAuth/provider calls."""

import asyncio
from datetime import timedelta

import pytest
from fastapi import HTTPException
from followthrough_connectors.google_calendar import CalendarConflict, CalendarWriteUncertain
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker

from app.auth import create_demo
from app.calendar_sync import PROVIDER, enqueue_project, run_once
from app.db import Base, ExternalMapping, IntegrationConnection, Outbox, Task, now


@pytest.fixture
def calendar():
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    factory = sessionmaker(engine, expire_on_commit=False)
    with factory() as db:
        payload = create_demo(db)
        task = db.scalar(select(Task).where(Task.workspace_id == payload["workspace"]["id"]))
        task.due_date = "2026-12-03"
        task.sync_state = "not_connected"
        connection = IntegrationConnection(
            workspace_id=task.workspace_id,
            provider=PROVIDER,
            external_workspace_id="calendar-synthetic",
            status="connected",
            config={
                "project_id": task.project_id,
                "calendar_id": "synthetic-calendar",
                "write_authorized": True,
            },
        )
        db.add(connection)
        db.commit()
        yield factory, task.id, connection.id
    engine.dispose()


class FakeCalendar:
    def __init__(self, factory, task_id, error=None):
        self.factory, self.task_id, self.error = factory, task_id, error
        self.calls = []

    async def upsert(self, task, operation_key):
        with self.factory() as db:
            row = db.scalar(select(Outbox).where(Outbox.operation_key == operation_key))
            assert row.state == "running" and row.lease_token
        self.calls.append(task)
        if self.error:
            raise self.error
        return {
            "id": "ft-synthetic-event",
            "etag": "etag-1",
            "htmlLink": "https://calendar.google.com/synthetic",
        }

    async def aclose(self):
        pass


def queue(factory, connection_id):
    with factory() as db:
        result = enqueue_project(db, db.get(IntegrationConnection, connection_id))
        db.commit()
        return result


def test_calendar_destination_exceeding_ledger_ceiling_rejected_before_queue(calendar):
    factory, task_id, connection_id = calendar
    with factory() as db:
        connection = db.get(IntegrationConnection, connection_id)
        connection.config = {**connection.config, "calendar_id": "x" * 121}
        with pytest.raises(HTTPException) as error:
            enqueue_project(db, connection)
        assert error.value.status_code == 422
        assert error.value.detail == "CALENDAR_DESTINATION_TOO_LONG"
        assert db.scalar(select(Outbox).where(Outbox.provider == PROVIDER)) is None


def test_versions_dedupe_actual_mapping_and_no_trello_state_override(calendar):
    factory, task_id, connection_id = calendar
    assert queue(factory, connection_id)["queued"] == 1
    assert queue(factory, connection_id)["queued"] == 0
    client = FakeCalendar(factory, task_id)

    async def get(connection):
        return client

    assert asyncio.run(run_once(factory, get))
    with factory() as db:
        mapping = db.scalar(select(ExternalMapping).where(ExternalMapping.provider == PROVIDER))
        assert mapping.last_synced_version == 1 and mapping.remote_revision == "etag-1"
        task = db.get(Task, task_id)
        assert task.sync_state == "not_connected"
        task.version = 2
        task.title = "Revised"
        db.commit()
    assert queue(factory, connection_id)["queued"] == 1
    asyncio.run(run_once(factory, get))
    assert client.calls[-1]["expected_remote_revision"] == "etag-1"
    assert len(client.calls) == 2


def test_unknown_remote_write_not_blindly_retried(calendar):
    factory, task_id, connection_id = calendar
    queue(factory, connection_id)
    client = FakeCalendar(factory, task_id, CalendarWriteUncertain("uncertain"))

    async def get(connection):
        return client

    assert asyncio.run(run_once(factory, get))
    assert not asyncio.run(run_once(factory, get))
    with factory() as db:
        row = db.scalar(select(Outbox).where(Outbox.provider == PROVIDER))
        assert row.state == "reconciliation" and row.error == "CALENDAR_WRITE_OUTCOME_UNKNOWN"
    assert len(client.calls) == 1


def test_expired_write_lease_enters_reconciliation_without_transport(calendar):
    factory, task_id, connection_id = calendar
    queue(factory, connection_id)
    with factory() as db:
        row = db.scalar(select(Outbox).where(Outbox.provider == PROVIDER))
        row.state = "running"
        row.lease_until = now() - timedelta(seconds=1)
        db.commit()

    async def forbidden(connection):
        raise AssertionError("must not call external provider")

    assert asyncio.run(run_once(factory, forbidden))
    with factory() as db:
        assert (
            db.scalar(select(Outbox).where(Outbox.provider == PROVIDER)).state == "reconciliation"
        )


def test_manual_remote_change_requires_review_and_no_mapping_overwrite(calendar):
    factory, task_id, connection_id = calendar
    queue(factory, connection_id)
    client = FakeCalendar(factory, task_id, CalendarConflict("REMOTE_CHANGED"))

    async def get(connection):
        return client

    asyncio.run(run_once(factory, get))
    with factory() as db:
        row = db.scalar(select(Outbox).where(Outbox.provider == PROVIDER))
        assert row.state == "failed" and row.error == "CALENDAR_REMOTE_CONFLICT_REVIEW_REQUIRED"
        assert (
            db.scalar(select(ExternalMapping).where(ExternalMapping.provider == PROVIDER)) is None
        )


def test_cleared_due_existing_mapping_is_review_not_silent_stale_success(calendar):
    factory, task_id, connection_id = calendar
    with factory() as db:
        task = db.get(Task, task_id)
        db.add(
            ExternalMapping(
                workspace_id=task.workspace_id,
                task_id=task.id,
                provider=PROVIDER,
                destination="synthetic-calendar",
                external_id="ft-synthetic",
                external_url="",
                last_synced_version=1,
                remote_revision="etag",
            )
        )
        task.due_date = None
        task.version = 2
        db.commit()
    result = queue(factory, connection_id)
    assert result["review_required"] == 1 and result["queued"] == 0
    with factory() as db:
        row = db.scalar(select(Outbox).where(Outbox.provider == PROVIDER))
        assert row.state == "failed" and row.error == "DUE_DATE_REMOVED_REVIEW_REQUIRED"
        assert db.get(Task, task_id).sync_state == "not_connected"
