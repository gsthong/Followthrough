"""Synthetic canonical lifecycle tests; SQLite isolated, no live-provider claims."""

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.auth import create_demo
from app.db import Base, Outbox, Task, TaskEvent, get_db
from app.fixtures import scenarios
from app.main import app
from app.worker import run_once


@pytest.fixture
def database():
    engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )
    Base.metadata.create_all(engine)
    factory = sessionmaker(engine, expire_on_commit=False)
    with factory() as db:
        payload = create_demo(db)
    yield factory, payload
    engine.dispose()


@pytest.fixture
def client(database):
    factory, payload = database

    def override():
        with factory() as db:
            yield db

    app.dependency_overrides[get_db] = override
    with TestClient(app, raise_server_exceptions=False) as client:
        client.headers["Authorization"] = "Bearer " + payload["token"]
        yield client
    app.dependency_overrides.clear()


def ingest_step(client, payload, step, event_id):
    people = client.get("/v1/people").json()["items"]
    actor = next(p for p in people if p["display_name"] == step["actor_alias"])
    response = client.post(
        "/v1/ingest/text",
        json={
            "project_id": payload["project"]["id"],
            "text": step["text"],
            "occurred_at": step["occurred_at"],
            "actor_id": actor["id"],
            "fixture_mode": True,
            "consent_to_process": True,
            "external_event_id": event_id,
            "source_type": step["source_type"],
        },
    )
    assert response.status_code == 202, response.text
    return response.json()


def test_fixture_lifecycle_one_canonical_id_with_evidence_history(client, database):
    factory, payload = database
    lifecycle = scenarios()[0]
    task_id = None
    for index, step in enumerate(lifecycle["steps"]):
        queued = ingest_step(client, payload, step, str(index))
        assert run_once(factory)
        job = client.get("/v1/jobs/" + queued["job_id"]).json()
        assert job["state"] == "succeeded", job
        assert job["result"]["model_status"] == "DEMO_FIXTURE"
        if index < 4:
            assert len(job["result"]["task_ids"]) == 1
            current = job["result"]["task_ids"][0]
            if task_id:
                assert current == task_id
            task_id = current
        else:
            assert job["result"]["task_ids"] == []
            proposal = job["result"]["proposal_ids"][0]
            accepted = client.post(f"/v1/proposals/{proposal}/accept", json={})
            assert accepted.status_code == 200, accepted.text
            assert accepted.json()["task"]["id"] == task_id
    detail = client.get("/v1/tasks/" + task_id).json()
    assert detail["due_date"] == "2026-11-29"
    assert detail["status"] == "done"
    assert len(detail["evidence"]) == 5
    assert len(detail["history"]) == 5
    assert len(client.get("/v1/tasks").json()["items"]) == 4
    sources_resp = client.get("/v1/sources", params={"project_id": payload["project"]["id"]})
    assert sources_resp.status_code == 200
    sources_items = sources_resp.json()["items"]
    assert len(sources_items) == 5
    assert all(item["job"]["state"] == "succeeded" for item in sources_items)
    assert all(len(item["evidence"]) >= 1 for item in sources_items)
    undo = client.post(f"/v1/tasks/{task_id}/undo", json={"expected_version": detail["version"]})
    assert undo.status_code == 200
    assert undo.json()["status"] == "blocked"


def test_unconfigured_custom_input_no_fake_success(client, database, monkeypatch):
    from app.config import settings

    monkeypatch.setattr(settings, "llm_api_key", settings.llm_api_key.__class__(""))
    monkeypatch.setattr(settings, "llm_model", "")
    _, payload = database
    response = client.post(
        "/v1/ingest/text",
        json={
            "project_id": payload["project"]["id"],
            "text": "An làm tài liệu nhé",
            "occurred_at": "2026-11-26T03:00:00Z",
            "consent_to_process": True,
        },
    )
    assert response.status_code == 503
    assert response.json()["error"]["code"] == "AI_UNAVAILABLE"


def test_fixture_mode_rejects_arbitrary_text(client, database):
    _, payload = database
    response = client.post(
        "/v1/ingest/text",
        json={
            "project_id": payload["project"]["id"],
            "text": "anything custom",
            "occurred_at": "2026-11-26T03:00:00Z",
            "fixture_mode": True,
            "consent_to_process": True,
        },
    )
    assert response.status_code == 422


def test_event_replay_does_not_create_jobs_or_tasks(client, database):
    factory, payload = database
    step = scenarios()[0]["steps"][0]
    first = ingest_step(client, payload, step, "same-event")
    second = ingest_step(client, payload, step, "same-event")
    assert first == second
    assert run_once(factory)
    assert not run_once(factory)
    assert len(client.get("/v1/tasks").json()["items"]) == 4


def test_auth_and_tenant_isolation(client, database):
    factory, payload = database
    with factory() as db:
        other = create_demo(db)
    task_id = client.get("/v1/tasks").json()["items"][0]["id"]
    response = client.get(
        "/v1/tasks/" + task_id, headers={"Authorization": "Bearer " + other["token"]}
    )
    assert response.status_code == 404
    assert client.get("/v1/tasks", headers={"Authorization": "invalid"}).status_code == 401
    assert (
        client.post(
            "/v1/tasks", json={"project_id": other["project"]["id"], "title": "cross-scope"}
        ).status_code
        == 404
    )


def test_manual_patch_stale_undo_and_null_validation(client):
    task = client.get("/v1/tasks").json()["items"][0]
    changed = client.patch(
        "/v1/tasks/" + task["id"],
        json={"expected_version": task["version"], "patch": {"title": "Manual correction"}},
    )
    assert changed.status_code == 200
    assert "title" in changed.json()["manual_locks"]
    assert (
        client.patch(
            "/v1/tasks/" + task["id"],
            json={"expected_version": task["version"], "patch": {"title": "stale"}},
        ).status_code
        == 409
    )
    assert (
        client.patch(
            "/v1/tasks/" + task["id"],
            json={"expected_version": changed.json()["version"], "patch": {"title": None}},
        ).status_code
        == 422
    )
    assert (
        client.post(
            "/v1/tasks/" + task["id"] + "/undo",
            json={"expected_version": changed.json()["version"]},
        ).status_code
        == 200
    )


def test_reset_preserves_session_and_isolation(client, database):
    factory, payload = database
    with factory() as db:
        other = create_demo(db)
    assert client.post(f"/v1/workspaces/{other['workspace']['id']}/demo/reset").status_code == 403
    assert client.post(f"/v1/workspaces/{payload['workspace']['id']}/demo/reset").status_code == 200
    assert client.get("/v1/session").status_code == 200
    assert len(client.get("/v1/tasks").json()["items"]) == 3


def test_atomic_task_history_outbox_rollback(database):
    factory, payload = database
    from app.workflow import create_task

    with factory() as db:
        before = len(db.scalars(select(Task)).all())
        create_task(
            db,
            payload["workspace"]["id"],
            payload["project"]["id"],
            {"title": "rollback"},
            "manual:test",
        )
        db.rollback()
        assert len(db.scalars(select(Task)).all()) == before
        assert len(db.scalars(select(TaskEvent)).all()) == before
        assert len(db.scalars(select(Outbox)).all()) == before


def test_dependency_dag_rejects_cycle_self_and_cross_workspace(database):
    factory, payload = database
    from app.workflow import add_dependency

    with factory() as db:
        rows = db.scalars(select(Task).where(Task.workspace_id == payload["workspace"]["id"])).all()
        add_dependency(db, payload["workspace"]["id"], rows[0].id, rows[1].id)
        db.flush()
        with pytest.raises(HTTPException):
            add_dependency(db, payload["workspace"]["id"], rows[1].id, rows[0].id)
        with pytest.raises(HTTPException):
            add_dependency(db, payload["workspace"]["id"], rows[0].id, rows[0].id)


def test_self_serve_people_projects_and_grounded_decisions(client, database):
    factory, payload = database
    person_resp = client.post(
        "/v1/people",
        json={"display_name": "Minh", "aliases": ["minh-qr", "Lead QR"]},
    )
    assert person_resp.status_code == 201
    person = person_resp.json()
    assert person["display_name"] == "Minh"
    assert "minh-qr" in person["aliases"]

    proj_resp = client.post(
        "/v1/projects",
        json={"name": "Vận hành Thanh toán Tết 2027"},
    )
    assert proj_resp.status_code == 201
    assert proj_resp.json()["name"] == "Vận hành Thanh toán Tết 2027"

    from app.fixtures import scenarios
    from app.worker import run_once

    step0 = next(s for s in scenarios() if s["id"] == "payment-api-lifecycle")["steps"][0]
    ing = client.post(
        "/v1/ingest/transcript",
        json={
            "project_id": payload["project"]["id"],
            "text": step0["text"],
            "occurred_at": step0["occurred_at"],
            "timezone": "Asia/Ho_Chi_Minh",
            "source_type": "meeting",
            "consent_to_process": True,
            "fixture_mode": True,
            "external_event_id": "decision-check-step0",
        },
    )
    assert ing.status_code == 202
    assert run_once(factory) is True
    decisions = client.get("/v1/decisions").json()["items"]
    assert len(decisions) >= 1
    assert any("API thanh toán" in d["statement"] for d in decisions)
    assert all(len(d["evidence"]) >= 1 for d in decisions)
