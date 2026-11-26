"""Canonical mutation/outbox integration using isolated DB and fake remote adapter."""

import asyncio

import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.auth import create_demo
from app.db import Base, ExternalMapping, IntegrationConnection, Outbox, Task
from app.workflow import create_task, mutate


@pytest.fixture
def store():
    engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )
    Base.metadata.create_all(engine)
    factory = sessionmaker(engine, expire_on_commit=False)
    with factory() as db:
        session = create_demo(db)
        workspace_id = session["workspace"]["id"]
        connection = IntegrationConnection(
            workspace_id=workspace_id,
            provider="trello",
            external_workspace_id="a" * 24,
            status="connected",
            config={
                "board_id": "a" * 24,
                "list_id": "b" * 24,
                "project_id": session["project"]["id"],
                "write_authorized": True,
            },
        )
        db.add(connection)
        db.flush()
        task = create_task(
            db,
            workspace_id,
            session["project"]["id"],
            {"title": "Synthetic sink test"},
            "manual:test",
        )
        task_id = task.id
        db.commit()
    yield factory, session, task_id
    engine.dispose()


class FakeAdapter:
    def __init__(self, mode="success"):
        self.mode = mode
        self.creates = 0
        self.updates = 0

    async def create(self, task, operation_key):
        self.creates += 1
        if self.mode == "unknown":
            from followthrough_connectors.trello import ReconciliationRequired

            raise ReconciliationRequired("TEST_UNKNOWN_OUTCOME")
        return {
            "external_id": "c" * 24,
            "external_url": "https://trello.com/c/synthetic",
            "remote_revision": "revision1",
            "remote_description": "Synthetic\n[FOLLOWTHROUGH:" + task["id"] + "]",
        }

    async def update(self, external_id, task, operation_key):
        self.updates += 1
        assert task["expected_remote_revision"] == "revision1"
        assert task["expected_remote_description"]
        return {
            "external_id": external_id,
            "external_url": "https://trello.com/c/synthetic",
            "remote_revision": "revision2",
            "remote_description": task["description"],
        }

    async def aclose(self):
        pass


def test_one_mapping_and_update_same_canonical_task(store, monkeypatch):
    from app import outbox_worker

    factory, session, task_id = store
    fake = FakeAdapter()
    monkeypatch.setattr(outbox_worker, "SessionLocal", factory)
    monkeypatch.setattr(outbox_worker, "adapter_for", lambda _: fake)
    assert asyncio.run(outbox_worker.run_once())
    with factory() as db:
        task = db.get(Task, task_id)
        assert task.sync_state == "synced"
        assert len(db.scalars(select(ExternalMapping)).all()) == 1
        mutate(
            db,
            task.workspace_id,
            task.id,
            task.version,
            {"title": "Updated synthetic task"},
            "manual:test",
            manual=True,
        )
        db.commit()
    assert asyncio.run(outbox_worker.run_once())
    assert fake.creates == 1 and fake.updates == 1
    with factory() as db:
        assert len(db.scalars(select(ExternalMapping)).all()) == 1
        assert db.get(Task, task_id).sync_state == "synced"


def test_unknown_remote_create_never_blindly_retried(store, monkeypatch):
    from app import outbox_worker

    factory, _, task_id = store
    fake = FakeAdapter("unknown")
    monkeypatch.setattr(outbox_worker, "SessionLocal", factory)
    monkeypatch.setattr(outbox_worker, "adapter_for", lambda _: fake)
    assert asyncio.run(outbox_worker.run_once())
    assert not asyncio.run(outbox_worker.run_once())
    assert fake.creates == 1
    with factory() as db:
        task = db.get(Task, task_id)
        mutate(
            db,
            task.workspace_id,
            task.id,
            task.version,
            {"title": "Later edit after unknown create"},
            "manual:test",
            manual=True,
        )
        db.commit()
    assert asyncio.run(outbox_worker.run_once())
    assert fake.creates == 1
    with factory() as db:
        task = db.get(Task, task_id)
        assert task.sync_state == "reconciliation"
        out = db.scalar(select(Outbox).where(Outbox.task_id == task_id))
        assert out.state == "reconciliation"


def test_expired_inflight_write_becomes_reconciliation_without_retry(store, monkeypatch):
    from datetime import timedelta

    from app import outbox_worker
    from app.db import now

    factory, _, task_id = store
    fake = FakeAdapter()
    monkeypatch.setattr(outbox_worker, "SessionLocal", factory)
    monkeypatch.setattr(outbox_worker, "adapter_for", lambda _: fake)
    with factory() as db:
        out = db.scalar(select(Outbox).where(Outbox.task_id == task_id))
        out.state = "running"
        out.lease_until = now() - timedelta(seconds=1)
        out.lease_token = "crashed-worker"
        db.commit()
    assert not asyncio.run(outbox_worker.run_once())
    assert fake.creates == 0
    with factory() as db:
        assert db.get(Task, task_id).sync_state == "reconciliation"
        assert db.scalar(select(Outbox).where(Outbox.task_id == task_id)).state == "reconciliation"


def test_incoming_trello_completion_does_not_echo_write(store):
    factory, session, task_id = store
    with factory() as db:
        task = db.get(Task, task_id)
        mutate(
            db,
            task.workspace_id,
            task.id,
            task.version,
            {"status": "done"},
            "trello-pull:test",
            operation="COMPLETE",
        )
        db.commit()
        out = db.scalar(select(Outbox).where(Outbox.task_id == task_id, Outbox.version == 2))
        assert out.state == "synced"
