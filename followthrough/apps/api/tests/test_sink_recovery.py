"""Recovery regressions: isolated file SQLite + fake adapter, never live Trello.

Separate DB sessions observe committed write intent before fake transport entry.
SQLite checks state transitions, NOT PostgreSQL row-lock/concurrency semantics.
"""

import asyncio
from datetime import timedelta

import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker

from app import outbox_worker, trello_routes
from app.auth import create_demo
from app.db import (
    Base,
    ExternalMapping,
    IntegrationConnection,
    Outbox,
    Person,
    Task,
    Workspace,
    now,
)
from app.workflow import create_task, mutate


@pytest.fixture
def sink_store(tmp_path, monkeypatch):
    engine = create_engine(f"sqlite:///{tmp_path / 'sink-recovery.sqlite'}")
    Base.metadata.create_all(engine)
    factory = sessionmaker(engine, expire_on_commit=False)
    monkeypatch.setattr(outbox_worker, "SessionLocal", factory)
    yield factory
    engine.dispose()


def add_workspace(factory, *, connection_id="10-active", authorized=True, queued=True):
    with factory() as db:
        session = create_demo(db)
        workspace_id = session["workspace"]["id"]
        project_id = session["project"]["id"]
        connection = IntegrationConnection(
            id=connection_id,
            workspace_id=workspace_id,
            provider="trello",
            external_workspace_id=connection_id,
            status="connected",
            config={
                "project_id": project_id,
                "board_id": "a" * 24,
                "list_id": "b" * 24,
                "done_list_id": "d" * 24,
                "write_authorized": authorized,
            },
        )
        db.add(connection)
        db.flush()
        task_id = None
        if queued:
            task = create_task(
                db,
                workspace_id,
                project_id,
                {"title": "Synthetic recovery task", "description": "Canonical description"},
                "manual:recovery-test",
            )
            task_id = task.id
        db.commit()
        return session, task_id


def add_mapping(factory, task_id):
    with factory() as db:
        task = db.get(Task, task_id)
        original = db.scalar(select(Outbox).where(Outbox.task_id == task_id))
        original.state = "synced"
        task.sync_state = "synced"
        db.add(
            ExternalMapping(
                workspace_id=task.workspace_id,
                task_id=task.id,
                provider="trello",
                destination="b" * 24,
                external_id="c" * 24,
                external_url="https://trello.com/c/synthetic-recovery",
                last_synced_version=task.version,
                remote_revision="last-confirmed-write",
                remote_description="Last confirmed description",
            )
        )
        db.commit()


class FakeSink:
    def __init__(self, factory, task_id, *, crash=False):
        self.factory = factory
        self.task_id = task_id
        self.crash = crash
        self.calls = []
        self.closed = 0

    async def write(self, operation, task, operation_key):
        # New connection/session must see COMMITTED intent before adapter await.
        with self.factory() as db:
            row = db.scalar(select(Outbox).where(Outbox.operation_key == operation_key))
            assert row.state == "running"
            assert row.attempts == 1
            assert row.lease_token
            assert row.lease_until > now().replace(tzinfo=None)
            assert row.task_id == self.task_id == task["id"]
            assert db.get(Task, task["id"]).workspace_id == row.workspace_id
        self.calls.append((operation, dict(task), operation_key))
        if self.crash:
            # BaseException bypasses worker Exception handler, like process cancellation.
            # Remote side effect may already exist; local success never committed.
            raise SimulatedProcessDeath()
        return {
            "external_id": "c" * 24,
            "external_url": "https://trello.com/c/synthetic-recovery",
            "remote_revision": "new-confirmed-write",
            "remote_description": task["description"],
        }

    async def create(self, task, operation_key):
        return await self.write("create", task, operation_key)

    async def update(self, external_id, task, operation_key):
        assert external_id == "c" * 24
        return await self.write("update", task, operation_key)

    async def aclose(self):
        self.closed += 1


class SimulatedProcessDeath(BaseException):
    pass


@pytest.mark.parametrize("mapped", [False, True], ids=["create", "update"])
def test_write_intent_committed_before_adapter_await(sink_store, monkeypatch, mapped):
    factory = sink_store
    _, task_id = add_workspace(factory)
    if mapped:
        add_mapping(factory, task_id)
        with factory() as db:
            task = db.get(Task, task_id)
            mutate(
                db,
                task.workspace_id,
                task.id,
                task.version,
                {"title": "Updated canonical title"},
                "manual:recovery-test",
                manual=True,
            )
            db.commit()
    fake = FakeSink(factory, task_id)
    monkeypatch.setattr(outbox_worker, "adapter_for", lambda _: fake)
    assert asyncio.run(outbox_worker.run_once()) is True
    assert [call[0] for call in fake.calls] == ["update" if mapped else "create"]
    with factory() as db:
        task = db.get(Task, task_id)
        assert task.sync_state == "synced"
        mapping = db.scalar(select(ExternalMapping).where(ExternalMapping.task_id == task_id))
        assert mapping.last_synced_version == task.version
        assert mapping.remote_revision == "new-confirmed-write"


def test_process_death_expired_intent_blocks_duplicate_and_later_mutation(sink_store, monkeypatch):
    factory = sink_store
    _, task_id = add_workspace(factory)
    fake = FakeSink(factory, task_id, crash=True)
    monkeypatch.setattr(outbox_worker, "adapter_for", lambda _: fake)
    with pytest.raises(SimulatedProcessDeath):
        asyncio.run(outbox_worker.run_once())
    with factory() as db:
        row = db.scalar(select(Outbox).where(Outbox.task_id == task_id))
        assert row.state == "running" and row.lease_token and row.attempts == 1
        assert db.scalar(select(ExternalMapping).where(ExternalMapping.task_id == task_id)) is None
        row.lease_until = now() - timedelta(seconds=1)
        db.commit()
    assert asyncio.run(outbox_worker.run_once()) is False
    with factory() as db:
        task = db.get(Task, task_id)
        row = db.scalar(select(Outbox).where(Outbox.task_id == task_id))
        assert row.state == task.sync_state == "reconciliation"
        assert row.error == "WRITE_LEASE_EXPIRED_OUTCOME_UNKNOWN"
        mutate(
            db,
            task.workspace_id,
            task.id,
            task.version,
            {"title": "Later change after crash"},
            "manual:recovery-test",
            manual=True,
        )
        db.commit()
    assert asyncio.run(outbox_worker.run_once()) is True
    assert asyncio.run(outbox_worker.run_once()) is False
    assert len(fake.calls) == 1
    with factory() as db:
        rows = db.scalars(select(Outbox).where(Outbox.task_id == task_id)).all()
        assert len(rows) == 2 and all(row.state == "reconciliation" for row in rows)
        assert db.get(Task, task_id).sync_state == "reconciliation"


@pytest.mark.parametrize("first_authorized", [True, False], ids=["idle-first", "readonly-first"])
def test_first_connection_does_not_starve_other_workspace(
    sink_store, monkeypatch, first_authorized
):
    factory = sink_store
    add_workspace(
        factory, connection_id="00-first", authorized=first_authorized, queued=not first_authorized
    )
    active, task_id = add_workspace(factory, connection_id="10-active")
    fake = FakeSink(factory, task_id)
    selected = []

    def adapter_for(connection):
        selected.append(connection.workspace_id)
        assert connection.workspace_id == active["workspace"]["id"]
        return fake

    monkeypatch.setattr(outbox_worker, "adapter_for", adapter_for)
    assert asyncio.run(outbox_worker.run_once()) is True
    assert selected == [active["workspace"]["id"]]
    assert len(fake.calls) == 1
    assert asyncio.run(outbox_worker.run_once()) is False


def test_pull_remote_edit_keeps_last_write_baseline_and_next_update_guard(sink_store, monkeypatch):
    factory = sink_store
    session, task_id = add_workspace(factory)
    add_mapping(factory, task_id)

    class FakeRead:
        closed = False

        async def read(self, external_id):
            return {
                "external_id": external_id,
                "status": "open",
                "archived": False,
                "remote_revision": "human-edit-revision",
                "remote_description": "Human notes",
            }

        async def aclose(self):
            self.closed = True

    reader = FakeRead()
    monkeypatch.setattr(trello_routes, "adapter", lambda _: reader)
    with factory() as db:
        context = {
            "workspace": db.get(Workspace, session["workspace"]["id"]),
            "person": db.get(Person, session["person"]["id"]),
        }
        result = asyncio.run(trello_routes.pull(context=context, db=db))
        assert result["updated"] == 0
    assert reader.closed
    with factory() as db:
        task = db.get(Task, task_id)
        mapping = db.scalar(select(ExternalMapping).where(ExternalMapping.task_id == task_id))
        assert task.sync_state == "reconciliation"
        assert task.version == mapping.last_synced_version == 1
        assert mapping.remote_revision == "last-confirmed-write"
        assert mapping.remote_description == "Last confirmed description"
        mutate(
            db,
            task.workspace_id,
            task.id,
            task.version,
            {"title": "Manual internal update"},
            "manual:recovery-test",
            manual=True,
        )
        db.commit()
    # Subsequent write must still use old baseline, allowing adapter to reject human edits.
    from followthrough_connectors.trello import RemoteConflict

    class RejectChangedRemote(FakeSink):
        async def update(self, external_id, task, operation_key):
            assert task["expected_remote_revision"] == "last-confirmed-write"
            assert task["expected_remote_description"] == "Last confirmed description"
            self.calls.append(("update", task, operation_key))
            raise RemoteConflict("SYNTHETIC_HUMAN_EDIT")

    fake = RejectChangedRemote(factory, task_id)
    monkeypatch.setattr(outbox_worker, "adapter_for", lambda _: fake)
    assert asyncio.run(outbox_worker.run_once()) is True
    assert len(fake.calls) == 1
    with factory() as db:
        row = db.scalar(select(Outbox).where(Outbox.task_id == task_id, Outbox.version == 2))
        assert row.state == "failed" and row.error == "REMOTE_CONFLICT_REVIEW_REQUIRED"
        mapping = db.scalar(select(ExternalMapping).where(ExternalMapping.task_id == task_id))
        assert mapping.remote_revision == "last-confirmed-write"
        assert mapping.remote_description == "Last confirmed description"
