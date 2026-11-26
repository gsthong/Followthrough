"""Real PostgreSQL tests, not SQLite concurrency substitutes.

Opt in with TEST_DATABASE_URL; creates random isolated workspaces, never drops schema.
"""

import os
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

import pytest
from fastapi import HTTPException
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker

from app.auth import create_demo
from app.db import Job, Outbox, Task, TaskEvent
from app.fixtures import scenarios
from app.ingestion import enqueue
from app.schemas import IngestInput
from app.worker import claim_job, run_once
from app.workflow import mutate

pytestmark = pytest.mark.skipif(
    not os.getenv("TEST_DATABASE_URL"), reason="real PostgreSQL TEST_DATABASE_URL not configured"
)


@pytest.fixture
def postgres():
    engine = create_engine(os.environ["TEST_DATABASE_URL"], pool_pre_ping=True)
    assert engine.dialect.name == "postgresql"
    factory = sessionmaker(engine, expire_on_commit=False)
    with factory() as db:
        payload = create_demo(db)
    yield factory, payload
    engine.dispose()


def test_postgres_optimistic_concurrent_writers_one_wins(postgres):
    factory, payload = postgres
    with factory() as db:
        task = db.scalar(
            select(Task).where(Task.workspace_id == payload["workspace"]["id"]).limit(1)
        )
        task_id, version = task.id, task.version
    barrier = Barrier(2)

    def write(title):
        with factory() as db:
            barrier.wait()
            try:
                changed = mutate(
                    db,
                    payload["workspace"]["id"],
                    task_id,
                    version,
                    {"title": title},
                    "manual:test",
                    manual=True,
                )
                db.commit()
                return changed.version
            except HTTPException as exc:
                db.rollback()
                return exc.status_code

    with ThreadPoolExecutor(max_workers=2) as pool:
        outcomes = list(pool.map(write, ["writer1", "writer2"]))
    assert sorted(outcomes) == [2, 409]
    with factory() as db:
        assert len(db.scalars(select(TaskEvent).where(TaskEvent.task_id == task_id)).all()) == 2
        assert len(db.scalars(select(Outbox).where(Outbox.task_id == task_id)).all()) == 2


def test_postgres_job_claim_skip_locked_no_double_claim(postgres):
    factory, payload = postgres
    step = scenarios()[0]["steps"][0]
    with factory() as db:
        from app.db import Workspace

        body = IngestInput(
            project_id=payload["project"]["id"],
            text=step["text"],
            occurred_at=step["occurred_at"],
            actor_id=payload["person"]["id"],
            fixture_mode=True,
            consent_to_process=True,
        )
        queued = enqueue(db, db.get(Workspace, payload["workspace"]["id"]), body)
        db.commit()
    # Lock our candidate while another session claims: SKIP LOCKED must not block it.
    with factory() as first:
        first.scalar(select(Job).where(Job.id == queued["job_id"]).with_for_update())
        with factory() as second:
            claimed = claim_job(second)
            assert claimed is None or claimed[0] != queued["job_id"]
        first.rollback()
    with factory() as db:
        job = db.get(Job, queued["job_id"])
        assert job.state == "pending"


def test_postgres_job_survives_session_restart_and_commits_atomic_results(postgres):
    factory, payload = postgres
    step = scenarios()[0]["steps"][0]
    with factory() as db:
        from app.db import Workspace

        body = IngestInput(
            project_id=payload["project"]["id"],
            text=step["text"],
            occurred_at=step["occurred_at"],
            actor_id=payload["person"]["id"],
            fixture_mode=True,
            consent_to_process=True,
        )
        queued = enqueue(db, db.get(Workspace, payload["workspace"]["id"]), body)
        db.commit()
    # New sessions process persisted source/job, not request memory.
    for _ in range(20):
        run_once(factory)
        with factory() as db:
            if db.get(Job, queued["job_id"]).state == "succeeded":
                break
    with factory() as db:
        job = db.get(Job, queued["job_id"])
        assert job.state == "succeeded"
        task_id = job.result["task_ids"][0]
        assert db.get(Task, task_id).workspace_id == payload["workspace"]["id"]
        assert len(db.scalars(select(TaskEvent).where(TaskEvent.task_id == task_id)).all()) == 1
        assert len(db.scalars(select(Outbox).where(Outbox.task_id == task_id)).all()) == 1
